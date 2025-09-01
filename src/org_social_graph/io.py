import json
import networkx as nx
from urllib.request import urlopen
import subprocess
from pathlib import Path

def get_content(url):
    '''
    Get content from URL.
    '''
    print(url)
    try:
        with urlopen(url) as response:
            return response.read().decode('utf-8')
    except Exception:
        print(f'failed: {url}')
        return


def json_serializer(target="data", schema="node_link"):
    '''
    Return a JSON serialization method.

    The target is either "data" (graph->data) or "graph" (data->graph).
    '''
    # graph = nx.DiGraph.copy(graph)
    params = dict()
    if schema == "node_link":
        # print("trying to warning of API change coming in nx 3.6")
        params = dict(edges="edges") 

    meth = getattr(nx, f'{schema}_{target}')

    def func(gord, *args, **kwds):
        kwds.update(params)
        return meth(gord, *args, **kwds)

    return func
    

def load_graph_from_json(jsonfile, schema="node_link"):
    '''
    Return nx graph from JSON as made by save_graph_to_json().
    '''
    meth = json_serializer("graph", schema)
    return meth(json.load(open(jsonfile, "r")))
    

def save_graph_to_json(graph, filename=None, schema="node_link"):
    """
    Save graph to a JSON form.

    Schema is one of networkx's "json graph" types.

    https://networkx.org/documentation/stable/reference/readwrite/json_graph.html

    If filename is None, return JSON-serializable PoD, else serialize to that file.
    """
    meth = json_serializer("data", schema)
    data = meth(graph)
    if filename is None:
        return data
    open(filename,"w").write(json.dumps(data))
    
    
def save_graph_to_dot(graph, filename=None):
    """
    Saves a networkx graph to dot, maybe run dot on that.

    If filename is None, return dot text, otherwise save dot text and if
    filename does not end in ".dot", process that dot file with the "dot"
    command.  A filename of "/dev/stdout" will write as if that were a dot file.
    """
    graph = graphviz_graph(graph)

    agraph = nx.nx_agraph.to_agraph(graph)
    text = agraph.to_string()

    if filename is None:
        return text

    want_file = Path(filename or "/dev/stdout")
    want_file.write_text(text)

    if filename == '/dev/stdout' or want_file.suffix == '.dot':
        return

    dot_file = want_file.with_suffix('.dot')
    dot_file.write_text(text)

    dot_cmd = 'dot -T %s -o "%s" "%s"' % (want_file.suffix[1:], want_file, dot_file)
    subprocess.run(dot_cmd, shell=True)


def graphviz_graph(graph):
    '''
    Return new graph with only attributes that graphviz knows.
    '''
    graph = nx.DiGraph.copy(graph)

    for node, data in graph.nodes(data=True):

        label_lines = list()

        nick = data.get("nick", [])
        if nick:
            label_lines.append(nick[0])

        title = data.get("title", [])
        if title:
            label_lines.append(title[0])

        label_lines.append(node)
        for link in data.get("link", []):
            label_lines.append(link)

        attr = dict(
            label = '\n'.join(label_lines),
        )
        graph.nodes[node].update(attr)

    return graph

def load(filename, json_schema="node_link", crawl_id="last"):
    '''
    Load a crawl graph from file.

    Load mechanism will be inferred by filename extension.

    A .json file loads with json_schema.
    A .db loads from database assuming crawl_id.
    '''
    if filename == "-":
        filename = "/dev/stdin"
    if filename.endswith(".json") or filename == "/dev/stdin":
        return load_graph_from_json(filename, json_schema)

    if filename.endswith(".db"):
        from .store import load_graph
        from .db import get_db_connection
        conn = get_db_connection(filename)
        try:
            cid = int(crawl_id)
        except ValueError:
            cid = None
        return load_graph(conn, cid)
    raise ValueError(f'unsupported load file: {filename}')

def dump(graph, filename, json_schema="node_link"):
    '''
    Dump a crawl graph to file.

    Dump mechanism will be inferred by filename extension.

    stdout assumes json

    A .json file dumps with json_schema.
    A .db stores to database.
    A .dot dumps to GraphViz dot.
    A known graphics file will produce .dot and convert to that format.
    '''
    if filename == "-":
        filename = "/dev/stdout"
    if filename.endswith(".json") or filename == "/dev/stdout":
        save_graph_to_json(graph, filename, json_schema)
        return

    if filename.endswith(".db"):
        from .store import store_graph
        from .db import create_database, get_db_connection
        dbfile = Path(filename)
        if not dbfile.exists():
            create_database(dbfile)
        conn = get_db_connection(dbfile)
        store_graph(conn, graph)
        return

    if filename.endswith((".dot", ".png", ".pdf", ".svg", ".jpg")):
        save_graph_to_dot(graph, filename)
        return

    raise ValueError(f'unsupported dump file: {filename}')

    
