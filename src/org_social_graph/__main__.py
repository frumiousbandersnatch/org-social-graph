'''
Main entry for org-social-graph
'''

import click
from pathlib import Path

@click.group()
def cli():
    """
    org-social-graph

    Crawl the org-social network to form graph representations.
    """
    pass


@cli.command("init")
@click.argument("dbfile")
def cmd_init(dbfile):
    '''
    Explicitly initialize an org-social-graph database.

    Note, a DB file is auto-initialized on first write.
    '''
    dbfile = Path(dbfile)
    if dbfile.exists():
        print(f'file exists: {dbfile}')
        return 1

    from org_social_graph import db
    db.create_database(dbfile)
    conn = db.get_db_connection(dbfile)
    print(conn)



@cli.command("spider")
@click.option('-o', '--output', default='/dev/stdout', 
              help='Output file (default stdout in dot format)')
@click.option('-d', '--depth', default=None, type=int,
              help='How deep from the seed to iterate')
@click.option('-j', '--json-schema', default="node_link",
              help='JSON schema to use, if JSON is saved')
@click.argument('seeds', nargs=-1)
def cmd_spider(output, depth, json_schema, seeds):
    '''
    Follow FOLLOW headers starting at seed URLs.

    A depth of 0 returns a graph containing only the seeds.  Default will crawl
    the full network.

    If output ends in .db, the results are saved to a database file.
    '''
    from org_social_graph.crawl import spider
    from org_social_graph.io import dump

    graph = spider(*seeds, depth=depth)

    dump(graph, output, json_schema)



@cli.command("tran")
@click.option('-o', '--output', default='/dev/stdout', 
              help='Output file (default stdout)')
@click.option('-j', '--json-schema-in', default="node_link",
              help='JSON schema to assume for input')
@click.option('-J', '--json-schema-out', default="node_link",
              help='JSON schema to assume for output')
@click.option('-c', '--crawl', default="last",
              help='The crawl ID or "last" if DB is input')
@click.argument("infile")
def cmd_tran(output, json_schema_in, json_schema_out, crawl, infile):
    '''
    Transfer a crawl graph between file formats.

    If a .db file is output, it creates a new data record.

    If a .db file is input, crawl can be a crawl ID or "last".

    If file is a known graphics format, a dot file is output and dot is run to
    generate the graphics form.
    '''
    from org_social_graph.io import load, dump
    
    graph = load(infile, json_schema_in, crawl)
    if graph is None:
        print(f'failed to load crawl graph from {infile}')
        return 1

    dump(graph, output, json_schema_out)


if __name__ == "__main__":
    cli()

    
