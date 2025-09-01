import sqlite3
import time
from typing import Dict, List, Any, Optional, Tuple
import networkx as nx

# Re-import constants and helper functions from the previous response
# (assuming they are in the same module or can be imported from org_social_graph)

# For demonstration, I'll copy the helper functions here, but in a real project
# they would be imported.
# --- Constants for Attribute and Relationship Types ---
DEFAULT_NODE_ATTR_TYPES = [
    ("nick", "TEXT", False),
    ("link", "URI", True),
    ("contact", "TEXT", True),
    ("avatar", "URI", False),
    ("title", "TEXT", False),
    ("description", "TEXT", False),
    ("avatar_data", "BLOB", False),
    ("avatar_mime", "TEXT", False),
]
DEFAULT_RELATIONSHIP_TYPES = [
    ("FOLLOWS", "One individual follows another's media production."),
]
DEFAULT_EDGE_ATTR_TYPES = [
    ("nickname", "TEXT", False),
]

def _get_or_create_node_id(conn: sqlite3.Connection, url: str) -> int:
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM nodes WHERE url = ?", (url,))
    result = cursor.fetchone()
    if result:
        return result[0]
    else:
        cursor.execute("INSERT INTO nodes (url) VALUES (?)", (url,))
        return cursor.lastrowid

def _get_or_create_type_id(
    conn: sqlite3.Connection,
    table_name: str,
    type_name: str,
    data_type: Optional[str] = None,
    is_list: Optional[bool] = None,
    description: Optional[str] = None
) -> int:
    cursor = conn.cursor()
    cursor.execute(f"SELECT id FROM {table_name} WHERE name = ?", (type_name,))
    result = cursor.fetchone()
    if result:
        return result[0]
    if table_name == 'node_attribute_types':
        if data_type is None or is_list is None: raise ValueError()
        cursor.execute(f"INSERT INTO {table_name} (name, data_type, is_list) VALUES (?, ?, ?)", (type_name, data_type, 1 if is_list else 0))
    elif table_name == 'relationship_types':
        cursor.execute(f"INSERT INTO {table_name} (name, description) VALUES (?, ?)", (type_name, description))
    elif table_name == 'edge_attribute_types':
        if data_type is None or is_list is None: raise ValueError()
        cursor.execute(f"INSERT INTO {table_name} (name, data_type, is_list) VALUES (?, ?, ?)", (type_name, data_type, 1 if is_list else 0))
    else: raise ValueError(f"Unknown table_name: {table_name}")
    return cursor.lastrowid

def _initialize_types(conn: sqlite3.Connection):
    for name, data_type, is_list in DEFAULT_NODE_ATTR_TYPES:
        _get_or_create_type_id(conn, 'node_attribute_types', name, data_type=data_type, is_list=is_list)
    for name, description in DEFAULT_RELATIONSHIP_TYPES:
        _get_or_create_type_id(conn, 'relationship_types', name, description=description)
    for name, data_type, is_list in DEFAULT_EDGE_ATTR_TYPES:
        _get_or_create_type_id(conn, 'edge_attribute_types', name, data_type=data_type, is_list=is_list)

# store_node and store_edge functions are assumed to be available as well
# from the previous response for completeness, but not copied here to save space.
# If you need them, please include them.
# The store_graph function is also assumed to be available.


def load_graph(conn: sqlite3.Connection, crawl_id: Optional[int] = None) -> Optional[nx.DiGraph]:
    """
    Loads a networkx.DiGraph from the database for a given crawl_id.
    If crawl_id is None, loads the most recent crawl.
    """
    cursor = conn.cursor()
    graph = nx.DiGraph()

    # 1. Determine the target crawl_id
    if crawl_id is None:
        cursor.execute("SELECT id FROM crawls ORDER BY start_time DESC LIMIT 1")
        result = cursor.fetchone()
        if not result:
            print("No crawls found in the database.")
            return None
        crawl_id = result[0]
        print(f"Loading most recent crawl (ID: {crawl_id}).")
    else:
        print(f"Loading crawl with ID: {crawl_id}.")

    # 2. Load Crawl Metadata
    cursor.execute("SELECT * FROM crawls WHERE id = ?", (crawl_id,))
    crawl_meta = cursor.fetchone()
    if not crawl_meta:
        print(f"Crawl with ID {crawl_id} not found.")
        return None
    
    # Store all non-id fields from crawls table as graph.graph attributes
    for key in crawl_meta.keys(): # Access keys by name as row_factory is sqlite3.Row
        if key != 'id':
            graph.graph[key] = crawl_meta[key]
    graph.graph['crawl_id'] = crawl_id # Also useful to have the ID itself

    # 3. Load Type Maps for efficient lookup
    node_attr_id_to_name_map: Dict[int, str] = {}
    node_attr_name_to_data_type_map: Dict[str, str] = {}
    cursor.execute("SELECT id, name, data_type FROM node_attribute_types")
    for row in cursor.fetchall():
        node_attr_id_to_name_map[row['id']] = row['name']
        node_attr_name_to_data_type_map[row['name']] = row['data_type']
    
    rel_id_to_name_map: Dict[int, str] = {}
    cursor.execute("SELECT id, name FROM relationship_types")
    for row in cursor.fetchall():
        rel_id_to_name_map[row['id']] = row['name']
    
    edge_attr_id_to_name_map: Dict[int, str] = {}
    cursor.execute("SELECT id, name FROM edge_attribute_types")
    for row in cursor.fetchall():
        edge_attr_id_to_name_map[row['id']] = row['name']

    # Dict to map DB node IDs to URLs
    db_node_id_to_url: Dict[int, str] = {}
    
    # 4. Load Nodes and their Attributes
    # Fetch all nodes discovered in this crawl
    cursor.execute(
        """
        SELECT 
            n.id AS node_id, 
            n.url, 
            cnd.is_seed, 
            cnd.depth
        FROM nodes AS n
        JOIN crawl_nodes_discovered AS cnd ON n.id = cnd.node_id
        WHERE cnd.crawl_id = ?
        """,
        (crawl_id,)
    )
    nodes_data = cursor.fetchall()
    
    # Fetch all TEXT attributes for nodes in this crawl
    cursor.execute(
        """
        SELECT 
            nav.node_id, 
            nav.attribute_type_id, 
            nav.value
        FROM node_attribute_text AS nav
        WHERE nav.discovered_at_crawl_id = ?
        """,
        (crawl_id,)
    )
    node_text_attrs_raw = cursor.fetchall()

    # Fetch all BLOB attributes for nodes in this crawl
    cursor.execute(
        """
        SELECT 
            nav.node_id, 
            nav.attribute_type_id, 
            nav.value
        FROM node_attribute_blob AS nav
        WHERE nav.discovered_at_crawl_id = ?
        """,
        (crawl_id,)
    )
    node_blob_attrs_raw = cursor.fetchall()

    # Organize node attributes
    node_attrs_temp: Dict[int, Dict[str, List[Any]]] = {} # {node_id: {attr_name: [values]}}

    for row in node_text_attrs_raw:
        node_id = row['node_id']
        attr_name = node_attr_id_to_name_map.get(row['attribute_type_id'])
        if attr_name:
            if node_id not in node_attrs_temp:
                node_attrs_temp[node_id] = {}
            if attr_name not in node_attrs_temp[node_id]:
                node_attrs_temp[node_id][attr_name] = []
            node_attrs_temp[node_id][attr_name].append(row['value'])
    
    for row in node_blob_attrs_raw:
        node_id = row['node_id']
        attr_name = node_attr_id_to_name_map.get(row['attribute_type_id'])
        if attr_name:
            if node_id not in node_attrs_temp:
                node_attrs_temp[node_id] = {}
            if attr_name not in node_attrs_temp[node_id]:
                node_attrs_temp[node_id][attr_name] = []
            node_attrs_temp[node_id][attr_name].append(row['value']) # Value is already bytes from DB

    for node_row in nodes_data:
        node_id = node_row['node_id']
        url = node_row['url']
        db_node_id_to_url[node_id] = url
        
        attrs = node_attrs_temp.get(node_id, {})
        # Add 'is_seed' and 'depth' back to node attributes as lists
        attrs['is_seed'] = [bool(node_row['is_seed'])]
        if node_row['depth'] is not None:
            attrs['depth'] = [node_row['depth']]
        
        graph.add_node(url, **attrs)
    print(f"Loaded {len(graph.nodes)} nodes and their attributes.")

    # 5. Load Edges and their Attributes
    # Fetch all edges for this crawl
    cursor.execute(
        """
        SELECT 
            e.id AS edge_id, 
            e.source_node_id, 
            e.target_node_id, 
            e.relationship_type_id
        FROM edges AS e
        WHERE e.discovered_at_crawl_id = ?
        """,
        (crawl_id,)
    )
    edges_data = cursor.fetchall()

    # Fetch all edge attributes for edges in this crawl
    cursor.execute(
        """
        SELECT 
            eav.edge_id, 
            eav.attribute_type_id, 
            eav.value_text
        FROM edge_attribute_values AS eav
        WHERE eav.discovered_at_crawl_id = ?
        """,
        (crawl_id,)
    )
    edge_attrs_raw = cursor.fetchall()

    # Organize edge attributes
    edge_attrs_temp: Dict[int, Dict[str, List[Any]]] = {} # {edge_id: {attr_name: [values]}}
    for row in edge_attrs_raw:
        edge_id = row['edge_id']
        attr_name = edge_attr_id_to_name_map.get(row['attribute_type_id'])
        if attr_name:
            if edge_id not in edge_attrs_temp:
                edge_attrs_temp[edge_id] = {}
            if attr_name not in edge_attrs_temp[edge_id]:
                edge_attrs_temp[edge_id][attr_name] = []
            edge_attrs_temp[edge_id][attr_name].append(row['value_text'])

    for edge_row in edges_data:
        edge_id = edge_row['edge_id']
        source_id = edge_row['source_node_id']
        target_id = edge_row['target_node_id']
        rel_type_id = edge_row['relationship_type_id']

        source_url = db_node_id_to_url.get(source_id)
        target_url = db_node_id_to_url.get(target_id)
        rel_name = rel_id_to_name_map.get(rel_type_id)

        if not source_url or not target_url or not rel_name:
            print(f"Warning: Missing data for edge {edge_id} (source: {source_id}, target: {target_id}, type: {rel_type_id}). Skipping.")
            continue
        
        attrs = edge_attrs_temp.get(edge_id, {})
        attrs['kind'] = [rel_name.lower()] # Store 'kind' as a list, matching original graph structure

        graph.add_edge(source_url, target_url, **attrs)
    print(f"Loaded {len(graph.edges)} edges and their attributes.")

    return graph

