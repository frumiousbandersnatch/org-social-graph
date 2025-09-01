import sqlite3
from importlib import resources
from typing import Optional

# Define the package path to the directory containing your SQL schema file
SQL_SCHEMA_PACKAGE = 'org_social_graph.sql' 
SQL_SCHEMA_FILENAME = 'schema.sql'

def create_database(db_path: str):
    """
    Connects to the SQLite database at db_path and creates all tables
    defined in the schema.sql file.
    """
    conn = None
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()

        # Read the schema DDL from the package resources
        # Using files() and read_text() is the modern way for importlib.resources (Python 3.9+)
        # For Python 3.7-3.8, you might use resource_string or open_binary.
        schema_ddl = resources.files(SQL_SCHEMA_PACKAGE).joinpath(SQL_SCHEMA_FILENAME).read_text()

        # Execute all DDL statements
        cursor.executescript(schema_ddl)
        conn.commit()
        print(f"Database schema created successfully at {db_path}")
    except sqlite3.Error as e:
        print(f"Error creating database: {e}")
        if conn:
            conn.rollback()
    finally:
        if conn:
            conn.close()

def get_db_connection(db_path: str) -> Optional[sqlite3.Connection]:
    """
    Establishes and returns a connection to the SQLite database.
    """
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row # Allows accessing columns by name
        return conn
    except sqlite3.Error as e:
        print(f"Error connecting to database: {e}")
        return None

# You could also add functions here to initialize common relationship types
# or node attribute types, but we'll do that in a later step.

# Example of how to use it (e.g., in a main script or test)
if __name__ == "__main__":
    # For testing, create a temporary in-memory database or a file-based one
    TEST_DB_PATH = ":memory:" # Or "test_org_social.db"
    
    print(f"Attempting to create database schema at {TEST_DB_PATH}...")
    create_database(TEST_DB_PATH)

    if TEST_DB_PATH != ":memory:":
        # You might want to delete the file after testing
        import os
        if os.path.exists(TEST_DB_PATH):
            print(f"Database file created: {TEST_DB_PATH}")
            # os.remove(TEST_DB_PATH) # Uncomment to clean up after testing
