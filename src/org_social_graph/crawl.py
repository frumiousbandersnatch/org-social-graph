import networkx as nx
from collections import defaultdict

from .io import get_content

def parse_header(text):
    '''
    Parse org-social file header lines.

    Fixme: assumes headers are all at the start of the file before any headings.
    Probably some legal org-social file will fali to parse with this function.
    '''

    hdict = defaultdict(list)

    for line in text.split("\n"):
        if line.startswith("*"):
            break
        if not line.startswith("#+"):
            continue
        key, value = line.split(' ', 1)
        if not key.endswith(":"):
            continue
        key = key[2:-1].lower()
        hdict[key].append(value)

    return hdict


def add_social_node(graph, url, depth):
    '''
    Add a social node identified by the URL.
    '''
    if url in graph:
        return

    text = get_content(url)
    if not text:
        graph.add_node(url, nick="")
        return
    data = parse_header(text)
    follows = data.pop("follow", [])
    graph.add_node(url, **data)

    if depth is not None:
        if depth == 0:
            return
        depth -= 1

    for follow in follows:
        parts = follow.split()
        if len(parts) == 2:
            furl = parts[1]
        else:
            furl = follow
        add_social_node(graph, furl, depth)
        graph.add_edge(url, furl)
        

def spider(*seeds, depth=None, name=""):
    '''
    Do a crawl of org-social network starting at seed URLs, return a graph.
    '''
    graph = nx.DiGraph()

    import socket
    import os
    graph.graph["hostname"] = socket.gethostname()
    graph.graph["username"] = os.getlogin()
    graph.graph["status"] = ""
    graph.graph["error_message"] = ""
    graph.graph["max_depth"] = -1 if depth is None else depth
    graph.graph["name"] = name

    try:
        for seed in seeds:
            add_social_node(graph, seed, depth)
    except Exception as err:
        graph.graph["status"] = "FAILED"
        graph.graph["error_message"] = str(err)
    else:
        graph.graph["status"] = "COMPLETED"
        
    return graph


if __name__ == "__main__":
    cli()
