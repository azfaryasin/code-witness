"""Production Cypher used for candidate discovery and evidence retrieval."""

COVERED_FUNCTIONS = """
MATCH (r:TestRun {key:$run})-[e:COVERS]->(f:FunctionVersion)
WHERE f.revision = r.revision
RETURN f.key, f.path, f.qualified_name, e.lines
ORDER BY f.path, f.qualified_name
"""

CANDIDATES = """
MATCH (:Repository {key:$repository})-[:HAS_COMMIT]->(c:Commit)-[:CONTAINS]->(d:Change)
WHERE c.sha IN $commits
OPTIONAL MATCH (d)-[m:MODIFIES]->(f)
RETURN d.key,c.sha,d.path,d.new_ranges,d.old_ranges,d.patch,
       f.key,f.qualified_name,f.start,f.end,f.revision,m.side,c.key
ORDER BY c.sha,d.path,f.qualified_name
LIMIT 5001
"""

# A coverage edge always targets the TestRun's exact revision. SAME_SOURCE is an explicit
# link between function versions in byte-identical files, not observed runtime execution.
DIRECT_EVIDENCE = """
MATCH (r:TestRun {key:$run})-[coverage:COVERS]->(f:FunctionVersion)
WHERE r.revision=f.revision AND f.key=$function
RETURN r.key, f.key, coverage.lines
"""

STATIC_EVIDENCE = """
MATCH (r:TestRun {key:$run})-[:COVERS]->(start:FunctionVersion)
MATCH p=(start)-[:STATIC_CALLS*1..3]->(target:FunctionVersion {key:$function})
WHERE ALL(n IN nodes(p) WHERE n.revision = r.revision)
RETURN [n IN nodes(p) | n.key] AS keys, length(p) AS distance
ORDER BY distance, keys
LIMIT 20
"""

CHANGES_COVERING_FUNCTIONS = """
MATCH (:Repository {key:$repository})-[:HAS_COMMIT]->(commit:Commit)-[:CONTAINS]->(change:Change)
MATCH (change)-[:MODIFIES {side:'new'}]->(f:FunctionVersion)<-[:COVERS]-(r:TestRun {key:$run})
WHERE f.revision=r.revision AND commit.sha IN $commits
RETURN change.key,f.key,r.key
"""

FILE_EVIDENCE = """
MATCH (r:TestRun {key:$run})-[c:COVERS_FILE]->(f:FileVersion {key:$file})
WHERE r.revision=f.revision
RETURN r.key,f.key,c.lines
"""

# The bounded induced subgraph returns the actual relationships supporting one suspect.
EVIDENCE_NODES = """
MATCH (n) WHERE n.key IN $ids
RETURN n.key,labels(n),coalesce(n.revision,n.sha),n.path,n.qualified_name,n.start,n.end ORDER BY n.key
"""
EVIDENCE_EDGES = """
MATCH (a)-[r]->(b) WHERE a.key IN $ids AND b.key IN $ids
RETURN a.key,b.key,type(r),r.role ORDER BY a.key,b.key,type(r)
"""
