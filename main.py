import argparse


def cmd_load(args):
    from src.graph.loader import load_graph
    from src.graph.schema import create_schema, drop_all
    from src.parsers.act_parser import ActParser
    from src.parsers.amendment_parser import AmendmentParser

    if args.reset:
        print("Dropping all existing data...")
        drop_all()

    print("Creating schema constraints and indexes...")
    create_schema()

    print("Parsing act.json...")
    act_parser = ActParser("data/act.json")
    act_nodes, act_rels = act_parser.parse()
    print(
        f"  Parsed {len(act_nodes)} nodes, {len(act_rels)} relationships from act.json"
    )

    print("Parsing amendment.pdf...")
    amendment_parser = AmendmentParser("data/amendment.pdf")
    amend_nodes, amend_rels = amendment_parser.parse()
    print(f"  Parsed {len(amend_nodes)} amendment nodes from amendment.pdf")

    all_nodes = act_nodes + amend_nodes
    all_rels = act_rels + amend_rels

    print("Loading data into Neo4j...")
    load_graph(all_nodes, all_rels)
    print("Done. Graph loaded successfully.")


def cmd_serve(args):
    import uvicorn

    print(f"Starting API server on {args.host}:{args.port}...")
    uvicorn.run("src.api.app:app", host=args.host, port=args.port, reload=args.reload)


def cmd_query(args):
    from src.api.routes import QueryRequest, QueryType, execute_query

    query_type = QueryType.cypher if args.cypher else QueryType.natural
    request = QueryRequest(query=args.query, type=query_type)
    result = execute_query(request)

    print(f"\nCypher: {result.cypher}\n")
    if result.answer:
        print(f"Answer:\n{result.answer}\n")
    if args.raw:
        print(f"Raw results ({len(result.raw_results)}):")
        for r in result.raw_results[:20]:
            print(f"  {r}")


def main():
    parser = argparse.ArgumentParser(
        description="Legal Knowledge Graph - Companies Act, 2013"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    load_parser = subparsers.add_parser("load", help="Parse data and load into Neo4j")
    load_parser.add_argument(
        "--reset", action="store_true", help="Drop all data before loading"
    )

    serve_parser = subparsers.add_parser("serve", help="Start the query API server")
    serve_parser.add_argument("--host", default="0.0.0.0")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--reload", action="store_true")

    query_parser = subparsers.add_parser("query", help="Run a query from the CLI")
    query_parser.add_argument("query", help="The query string")
    query_parser.add_argument(
        "--cypher", action="store_true", help="Treat input as raw Cypher"
    )
    query_parser.add_argument("--raw", action="store_true", help="Show raw results")

    args = parser.parse_args()
    handlers = {"load": cmd_load, "serve": cmd_serve, "query": cmd_query}
    handlers[args.command](args)


if __name__ == "__main__":
    main()
