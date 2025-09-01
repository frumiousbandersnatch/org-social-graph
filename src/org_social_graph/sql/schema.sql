-- Table: crawls
-- Stores metadata about each individual crawl run.
CREATE TABLE IF NOT EXISTS crawls (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    start_time INTEGER NOT NULL,            -- Unix epoch seconds
    stop_time INTEGER,                      -- Unix epoch seconds (NULL if not yet stopped)
    hostname TEXT,
    username TEXT,
    status TEXT NOT NULL DEFAULT 'IN_PROGRESS', -- e.g., 'IN_PROGRESS', 'COMPLETED', 'FAILED'
    error_message TEXT,
    max_depth INTEGER NOT NULL DEFAULT -1,  -- -1 for unlimited depth
    name TEXT                               -- Optional descriptive name for the crawl
);

-- Table: nodes
-- Stores unique identifiers (URLs) for individuals in the network.
-- All other individual-specific data (attributes) are stored in node_attribute_text and node_attribute_blob.
CREATE TABLE IF NOT EXISTS nodes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL UNIQUE
);

-- Table: node_attribute_types
-- Defines the types of attributes that nodes can have.
-- This allows for extensible attribute lists without schema changes.
-- The =data_type= column guides which attribute value table to use.
CREATE TABLE IF NOT EXISTS node_attribute_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,              -- e.g., 'nick', 'link', 'avatar', 'avatar_data', 'title', 'description'
    data_type TEXT NOT NULL,                -- 'TEXT', 'URI', or 'BLOB'. This determines where the value is stored.
    is_list BOOLEAN NOT NULL DEFAULT 0      -- 1 if attribute can conceptually have multiple values (e.g., 'link', 'contact'), 0 otherwise
);

-- Table: node_attribute_text
-- Stores TEXT or URI values for node attributes, tracking their history across crawls.
-- Multiple entries for the same node, attribute_type, and crawl are allowed to represent lists.
CREATE TABLE IF NOT EXISTS node_attribute_text (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id INTEGER NOT NULL,
    attribute_type_id INTEGER NOT NULL,
    value TEXT NOT NULL,                    -- For TEXT or URI attributes (display name, bio, links, contacts)
    discovered_at_crawl_id INTEGER NOT NULL, -- The crawl when this attribute value was observed
    FOREIGN KEY (node_id) REFERENCES nodes(id),
    FOREIGN KEY (attribute_type_id) REFERENCES node_attribute_types(id),
    FOREIGN KEY (discovered_at_crawl_id) REFERENCES crawls(id)
);
CREATE INDEX IF NOT EXISTS idx_node_attr_text_node_type_disc ON node_attribute_text (node_id, attribute_type_id, discovered_at_crawl_id);


-- Table: node_attribute_blob
-- Stores BLOB values for node attributes, tracking their history across crawls.
-- Multiple entries for the same node, attribute_type, and crawl are allowed.
CREATE TABLE IF NOT EXISTS node_attribute_blob (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    node_id INTEGER NOT NULL,
    attribute_type_id INTEGER NOT NULL,
    value BLOB NOT NULL,                    -- For BLOB attributes (e.g., avatar_data)
    discovered_at_crawl_id INTEGER NOT NULL, -- The crawl when this attribute value was observed
    FOREIGN KEY (node_id) REFERENCES nodes(id),
    FOREIGN KEY (attribute_type_id) REFERENCES node_attribute_types(id),
    FOREIGN KEY (discovered_at_crawl_id) REFERENCES crawls(id)
);
CREATE INDEX IF NOT EXISTS idx_node_attr_blob_node_type_disc ON node_attribute_blob (node_id, attribute_type_id, discovered_at_crawl_id);


-- Table: relationship_types
-- Defines the types of relationships (edges) in the network.
CREATE TABLE IF NOT EXISTS relationship_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,              -- e.g., 'FOLLOWS', 'MENTION'
    description TEXT
);

-- Table: edges
-- Represents directed relationships between nodes.
-- Each row represents that a relationship was observed in a specific crawl.
CREATE TABLE IF NOT EXISTS edges (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source_node_id INTEGER NOT NULL,
    target_node_id INTEGER NOT NULL,
    relationship_type_id INTEGER NOT NULL,
    discovered_at_crawl_id INTEGER NOT NULL, -- The crawl when this relationship was observed
    UNIQUE (source_node_id, target_node_id, relationship_type_id, discovered_at_crawl_id), -- An edge is unique per crawl
    FOREIGN KEY (source_node_id) REFERENCES nodes(id),
    FOREIGN KEY (target_node_id) REFERENCES nodes(id),
    FOREIGN KEY (relationship_type_id) REFERENCES relationship_types(id),
    FOREIGN KEY (discovered_at_crawl_id) REFERENCES crawls(id)
);
CREATE INDEX IF NOT EXISTS idx_edges_source_target_type_disc ON edges (source_node_id, target_node_id, relationship_type_id, discovered_at_crawl_id);


-- Table: edge_attribute_types
-- Defines the types of attributes that edges can have.
-- Currently just 'nickname' for 'FOLLOWS' relationships.
CREATE TABLE IF NOT EXISTS edge_attribute_types (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,              -- e.g., 'nickname'
    data_type TEXT NOT NULL,                -- e.g., 'TEXT'. This determines where the value is stored (implicitly value_text).
    is_list BOOLEAN NOT NULL DEFAULT 0      -- 1 if attribute can conceptually have multiple values, 0 otherwise
);

-- Table: edge_attribute_values
-- Stores the actual values of edge attributes, tracking their history.
-- Currently assumed to only store TEXT values based on 'nickname' example.
CREATE TABLE IF NOT EXISTS edge_attribute_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    edge_id INTEGER NOT NULL,
    attribute_type_id INTEGER NOT NULL,
    value_text TEXT NOT NULL,               -- For TEXT attributes (e.g., nickname)
    discovered_at_crawl_id INTEGER NOT NULL, -- The crawl when this attribute value was observed
    FOREIGN KEY (edge_id) REFERENCES edges(id),
    FOREIGN KEY (attribute_type_id) REFERENCES edge_attribute_types(id),
    FOREIGN KEY (discovered_at_crawl_id) REFERENCES crawls(id)
);
CREATE INDEX IF NOT EXISTS idx_edge_attr_edge_type_disc ON edge_attribute_values (edge_id, attribute_type_id, discovered_at_crawl_id);


-- Table: crawl_nodes_discovered
-- Links crawls to the nodes that were discovered during that crawl,
-- and indicates which of them were seed nodes.
CREATE TABLE IF NOT EXISTS crawl_nodes_discovered (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    crawl_id INTEGER NOT NULL,
    node_id INTEGER NOT NULL,
    is_seed BOOLEAN NOT NULL DEFAULT 0,     -- 1 if this node was a seed for this crawl, 0 otherwise
    depth INTEGER,                          -- The path length from a seed in this crawl to this node
    UNIQUE (crawl_id, node_id),             -- A node is discovered only once per crawl
    FOREIGN KEY (crawl_id) REFERENCES crawls(id),
    FOREIGN KEY (node_id) REFERENCES nodes(id)
);
CREATE INDEX IF NOT EXISTS idx_crawl_nodes_crawl_id ON crawl_nodes_discovered (crawl_id);
CREATE INDEX IF NOT EXISTS idx_crawl_nodes_node_id ON crawl_nodes_discovered (node_id);

