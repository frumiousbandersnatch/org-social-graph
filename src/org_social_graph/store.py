'''
Handle storing data to DB.
'''

import sqlite3
import time
from typing import Dict, List, Any, Optional, Tuple
import networkx as nx

# --- Constants for Attribute and Relationship Types ---

# Default Node Attribute Types (name, data_type, is_list)
# data_type is primarily a hint for the application. All non-BLOB values
# are stored in node_attribute_text as TEXT.
DEFAULT_NODE_ATTR_TYPES = [
    ("nick", "TEXT", False),
    ("link", "URI", True),      # Stored in node_attribute_text as TEXT
    ("contact", "TEXT", True),  # Stored in node_attribute_text as TEXT
    ("avatar", "URI", False),   # Stored in node_attribute_text as TEXT
    ("title", "TEXT", False),
    ("description", "TEXT", False),
    ("avatar_data", "BLOB", False), # Stored in node_attribute_blob
    ("avatar_mime", "TEXT", False), # Stored in node_attribute_text
]

# Default Relationship Types (name, description)
DEFAULT_RELATIONSHIP_TYPES = [
    ("FOLLOWS", "One individual follows another's media production."),
]

# Default Edge Attribute Types (name, data_type, is_list)
# All edge attributes are currently TEXT, stored in edge_attribute_values.value_text
DEFAULT_EDGE_ATTR_TYPES = [
    ("nickname", "TEXT", False),
]

# --- Helper Functions ---

def _get_or_create_node_id(conn: sqlite3.Connection, url: str) -> int:
    """
    Gets the ID for a given node URL, creating the node if it doesn't exist.
    """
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
    table_name: str, # 'node_attribute_types', 'relationship_types', 'edge_attribute_types'
    type_name: str,
    data_type: Optional[str] = None, # For attr types
    is_list: Optional[bool] = None, # For attr types
    description: Optional[str] = None # For relationship types
) -> int:
    """
    Generic function to get or create IDs for various type tables.
    It inserts if the type doesn't exist, otherwise returns the existing ID.
    """
    cursor = conn.cursor()
    # Check if exists first
    cursor.execute(f"SELECT id FROM {table_name} WHERE name = ?", (type_name,))
    result = cursor.fetchone()
    if result:
        return result[0]
    
    # If not exists, insert
    if table_name == 'node_attribute_types':
        if data_type is None or is_list is None:
            raise ValueError(f"data_type and is_list must be provided for new node_attribute_types (name={type_name})")
        cursor.execute(
            f"INSERT INTO {table_name} (name, data_type, is_list) VALUES (?, ?, ?)",
            (type_name, data_type, 1 if is_list else 0)
        )
    elif table_name == 'relationship_types':
        cursor.execute(
            f"INSERT INTO {table_name} (name, description) VALUES (?, ?)",
            (type_name, description)
        )
    elif table_name == 'edge_attribute_types':
        if data_type is None or is_list is None:
            raise ValueError(f"data_type and is_list must be provided for new edge_attribute_types (name={type_name})")
        cursor.execute(
            f"INSERT INTO {table_name} (name, data_type, is_list) VALUES (?, ?, ?)",
            (type_name, data_type, 1 if is_list else 0)
        )
    else:
        raise ValueError(f"Unknown table_name for _get_or_create_type_id: {table_name}")
    
    return cursor.lastrowid

def _initialize_types(conn: sqlite3.Connection):
    """Initializes default node, relationship, and edge attribute types if they don't exist."""
    print("Initializing default attribute and relationship types...")
    # Node Attribute Types
    for name, data_type, is_list in DEFAULT_NODE_ATTR_TYPES:
        _get_or_create_type_id(conn, 'node_attribute_types', name, data_type=data_type, is_list=is_list)
    # Relationship Types
    for name, description in DEFAULT_RELATIONSHIP_TYPES:
        _get_or_create_type_id(conn, 'relationship_types', name, description=description)
    # Edge Attribute Types
    for name, data_type, is_list in DEFAULT_EDGE_ATTR_TYPES:
        _get_or_create_type_id(conn, 'edge_attribute_types', name, data_type=data_type, is_list=is_list)
    # No conn.commit() here, as this will be part of the larger store_graph transaction.
    print("Default types initialized.")

# --- Core Storage Functions ---

def store_node(
    conn: sqlite3.Connection,
    crawl_id: int,
    node_url: str,
    node_attrs: Dict[str, List[Any]], # networkx stores all attrs as lists of values
    node_attribute_type_map: Dict[str, Tuple[int, str]] # map: attr_name -> (id, data_type)
) -> int:
    """
    Stores a single node's URL and its attributes discovered in a crawl.
    Returns the node's database ID.
    """
    node_id = _get_or_create_node_id(conn, node_url)
    cursor = conn.cursor()

    # Store node attributes
    for attr_name, attr_values in node_attrs.items():
        if not isinstance(attr_values, list): # Ensure attr_values is a list as per networkx spec
            attr_values = [attr_values] # Wrap single values in a list

        if not attr_values: # Skip empty attribute lists
            continue

        attr_type_info = node_attribute_type_map.get(attr_name)
        if not attr_type_info:
            print(f"Warning: Node attribute type '{attr_name}' not defined. Skipping for node {node_url}.")
            continue

        attr_type_id, attr_data_type = attr_type_info

        # Iterate through values as networkx stores them as lists
        for value in attr_values:
            if attr_data_type == 'TEXT' or attr_data_type == 'URI':
                # Ensure value is converted to string for TEXT/URI storage
                value_str = str(value) if value is not None else ''
                cursor.execute(
                    "INSERT INTO node_attribute_text (node_id, attribute_type_id, value, discovered_at_crawl_id) VALUES (?, ?, ?, ?)",
                    (node_id, attr_type_id, value_str, crawl_id)
                )
            elif attr_data_type == 'BLOB':
                # Convert value to bytes for BLOB storage.
                # Assuming `value` can be a string that needs encoding or is already bytes.
                value_bytes: bytes
                if isinstance(value, str):
                    # Attempt a common encoding; you might need more specific handling
                    # depending on how your crawler retrieves/encodes binary data.
                    try:
                        value_bytes = value.encode('utf-8')
                    except UnicodeEncodeError:
                        print(f"Warning: Could not encode BLOB attribute '{attr_name}' value (string) for node {node_url} using UTF-8.")
                        value_bytes = value.encode('latin1', errors='ignore') # Fallback
                elif value is None:
                    value_bytes = b''
                else:
                    # Assume it's already bytes or a bytearray
                    value_bytes = bytes(value)

                cursor.execute(
                    "INSERT INTO node_attribute_blob (node_id, attribute_type_id, value, discovered_at_crawl_id) VALUES (?, ?, ?, ?)",
                    (node_id, attr_type_id, value_bytes, crawl_id)
                )
            else:
                print(f"Warning: Unknown data type '{attr_data_type}' for attribute '{attr_name}' for node {node_url}. Skipping.")
    return node_id

def store_edge(
    conn: sqlite3.Connection,
    crawl_id: int,
    source_node_id: int,
    target_node_id: int,
    edge_attrs: Dict[str, List[Any]], # networkx stores all attrs as lists of values
    relationship_type_map: Dict[str, int], # map: rel_name -> id
    edge_attribute_type_map: Dict[str, Tuple[int, str]] # map: attr_name -> (id, data_type)
) -> Optional[int]:
    """
    Stores a single edge and its attributes discovered in a crawl.
    Returns the edge's database ID or None if an issue occurred.
    """
    cursor = conn.cursor()

    # Determine relationship type
    # Expecting 'kind' to be a list in edge_attrs, taking the first element.
    rel_kind_list = edge_attrs.get('kind', [])
    rel_kind = rel_kind_list[0] if rel_kind_list else 'FOLLOWS' # Default to FOLLOWS
    
    relationship_type_id = relationship_type_map.get(rel_kind.upper())

    if not relationship_type_id:
        print(f"Warning: Relationship type '{rel_kind}' not found in map for edge from {source_node_id} to {target_node_id}. Skipping edge.")
        return None

    try:
        cursor.execute(
            "INSERT INTO edges (source_node_id, target_node_id, relationship_type_id, discovered_at_crawl_id) VALUES (?, ?, ?, ?)",
            (source_node_id, target_node_id, relationship_type_id, crawl_id)
        )
        edge_id = cursor.lastrowid
    except sqlite3.IntegrityError:
        # This occurs if the (source_node_id, target_node_id, relationship_type_id, discovered_at_crawl_id)
        # UNIQUE constraint is violated.
        # This implies a duplicate edge for the same crawl, which shouldn't happen from a well-behaved crawler.
        print(f"Warning: Edge from {source_node_id} to {target_node_id} of type {rel_kind} already recorded for crawl {crawl_id}. Skipping edge attributes.")
        # If the edge already exists, we can't insert attributes for a new edge_id.
        # So we just return None and effectively skip attribute storage for this "duplicate" edge.
        return None

    # Store edge attributes (e.g., 'nickname')
    for attr_name, attr_values in edge_attrs.items():
        if not isinstance(attr_values, list): # Ensure attr_values is a list
            attr_values = [attr_values] # Wrap single values in a list

        if not attr_values:
            continue
        
        # Skip 'kind' as it defines the relationship type, not an edge attribute to store separately.
        if attr_name == 'kind':
            continue

        attr_type_info = edge_attribute_type_map.get(attr_name)
        if not attr_type_info:
            print(f"Warning: Edge attribute type '{attr_name}' not defined. Skipping for edge {edge_id}.")
            continue

        attr_type_id, attr_data_type = attr_type_info # Currently, all edge attributes are TEXT

        for value in attr_values:
            value_str = str(value) if value is not None else ''
            cursor.execute(
                "INSERT INTO edge_attribute_values (edge_id, attribute_type_id, value_text, discovered_at_crawl_id) VALUES (?, ?, ?, ?)",
                (edge_id, attr_type_id, value_str, crawl_id)
            )
    return edge_id


def store_graph(conn: sqlite3.Connection, graph: nx.DiGraph) -> Optional[int]:
    """
    Stores a networkx.DiGraph representing a crawl into the SQLite database.
    Assumes crawl metadata is stored in graph.graph dictionary.
    Returns the ID of the new crawl record, or None if an error occurred.
    """
    crawl_id: Optional[int] = None
    try:
        cursor = conn.cursor()

        # --- 1. Store Crawl Metadata ---
        # Use current time if stop_time is not provided, and ensure start_time is present
        start_time = graph.graph.get('start_time', int(time.time()))
        stop_time = graph.graph.get('stop_time', int(time.time()))
        
        cursor.execute(
            "INSERT INTO crawls (start_time, stop_time, hostname, username, status, error_message, max_depth, name) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (
                start_time,
                stop_time,
                graph.graph.get('hostname'),
                graph.graph.get('username'),
                graph.graph.get('status', 'COMPLETED'), # Default to COMPLETED
                graph.graph.get('error_message'),
                graph.graph.get('max_depth', -1), # Default to -1 (unlimited depth)
                graph.graph.get('name')
            )
        )
        crawl_id = cursor.lastrowid
        print(f"Crawl metadata stored. Crawl ID: {crawl_id}")

        # --- 2. Initialize and Cache Type Maps ---
        # Ensure default types are present (these insertions are part of the current transaction)
        _initialize_types(conn) 

        # Now, query to get the IDs for our maps
        node_attribute_type_map = {}
        cursor.execute("SELECT name, id, data_type FROM node_attribute_types")
        for name, _id, data_type in cursor.fetchall():
            node_attribute_type_map[name] = (_id, data_type)
        
        relationship_type_map = {}
        cursor.execute("SELECT name, id FROM relationship_types")
        for name, _id in cursor.fetchall():
            relationship_type_map[name] = _id

        edge_attribute_type_map = {}
        cursor.execute("SELECT name, id, data_type FROM edge_attribute_types")
        for name, _id, data_type in cursor.fetchall():
            edge_attribute_type_map[name] = (_id, data_type)

        # --- 3. Store Nodes and their Attributes ---
        node_url_to_id: Dict[str, int] = {} # Map networkx URL to DB node_id
        for node_url, node_attrs in graph.nodes(data=True):
            db_node_id = store_node(conn, crawl_id, node_url, node_attrs, node_attribute_type_map)
            node_url_to_id[node_url] = db_node_id
            
            # Record node discovery in crawl_nodes_discovered
            # Assuming 'is_seed' and 'depth' are lists from networkx graph node attributes
            is_seed_list = node_attrs.get('is_seed', [False])
            is_seed = is_seed_list[0] if is_seed_list else False

            depth_list = node_attrs.get('depth', [None])
            depth = depth_list[0] if depth_list else None # Can be None if depth not recorded
            
            cursor.execute(
                "INSERT INTO crawl_nodes_discovered (crawl_id, node_id, is_seed, depth) VALUES (?, ?, ?, ?)",
                (crawl_id, db_node_id, 1 if is_seed else 0, depth)
            )
        print(f"Stored {len(graph.nodes)} nodes and their attributes.")

        # --- 4. Store Edges and their Attributes ---
        for source_url, target_url, edge_attrs in graph.edges(data=True):
            source_node_id = node_url_to_id.get(source_url)
            target_node_id = node_url_to_id.get(target_url)

            if source_node_id is None:
                print(f"Warning: Source node URL '{source_url}' not found in DB mapping for edge. Skipping edge.")
                continue
            if target_node_id is None:
                print(f"Warning: Target node URL '{target_url}' not found in DB mapping for edge. Skipping edge.")
                continue

            store_edge(
                conn, crawl_id, source_node_id, target_node_id,
                edge_attrs, relationship_type_map, edge_attribute_type_map
            )
        print(f"Stored {len(graph.edges)} edges and their attributes.")

        conn.commit()
        print(f"Crawl ID {crawl_id} data successfully committed.")
        return crawl_id

    except sqlite3.Error as e:
        print(f"Database error storing graph for crawl ID {crawl_id if crawl_id else 'N/A'}: {e}")
        conn.rollback() # Rollback on database errors
        return None
    except Exception as e:
        print(f"An unexpected error occurred while storing graph for crawl ID {crawl_id if crawl_id else 'N/A'}: {e}")
        conn.rollback() # Rollback on any other errors
        return None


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

