
import time, random, string, statistics
from datetime import datetime, timedelta, UTC
from pymongo import MongoClient

# Connecting to Atlas
ATLAS_URI = "mongodb+srv://Ziyang0330:Ziyang0330@ziyang.3b1zpb9.mongodb.net/"
import time, random, string, statistics
from datetime import datetime, timedelta
from pymongo import MongoClient
ATLAS_URI = "mongodb+srv://Ziyang0330:Ziyang0330@ziyang.3b1zpb9.mongodb.net/"
client = MongoClient(ATLAS_URI)  # PyMongo connects via MongoClient(connection_uri).
client.admin.command("ping")
print("✅ Connected to Atlas")

db = client["companyDB"]
col = db["employees"]

#Generating Dataset
DEPTS = ["IT", "HR", "Finance", "Marketing", "Sales", "Operations", "Legal"]
def random_name():
    return random.choice(string.ascii_uppercase) + "".join(random.choices(string.ascii_lowercase, k=7))
def gen_employee(i: int):
    return {
        "employeeId": i,
        "name": random_name(),
        "department": random.choice(DEPTS),
        "salary": random.randint(2500, 15000),
        "joinDate": datetime.now(UTC) - timedelta(days=random.randint(1, 3650))
    }
def load_data(n, batch=2000):
    col.drop()  # reset collection
    docs = []
    for i in range(1, n + 1):
        docs.append(gen_employee(i))
        if len(docs) == batch:
            col.insert_many(docs)
            docs = []
    if docs:
        col.insert_many(docs)
    print(f"✅ Inserted {n} documents")


def ensure_data(n=100_000):
    current = col.estimated_document_count()
    if current >= n:
        print(f"✅ Data already exists ({current} docs). Skipping data generation.")
        return

    print(f"⚠️ Only {current} docs found. Generating {n} docs...")
    load_data(n)


#Evaluation metrics
def explain_stats(filter_q, projection=None):
    cursor = col.find(filter_q, projection) if projection else col.find(filter_q)
    exp = cursor.explain()
    es = exp.get("executionStats", {})

    return {
        "exec_ms": es.get("executionTimeMillis"),
        "docs_examined": es.get("totalDocsExamined"),
        "keys_examined": es.get("totalKeysExamined"),
        "n_returned": es.get("nReturned"),
    }


def wall_ms(filter_q, projection=None):
    start = time.perf_counter()
    cursor = col.find(filter_q, projection) if projection else col.find(filter_q)
    _ = list(cursor)  # force full retrieval
    end = time.perf_counter()
    return (end - start) * 1000

def bench_case(name, filter_q, projection=None, repeats=20, warmup=2):
    #warmup twice
    for _ in range(warmup):
        wall_ms(filter_q, projection)

    exec_times, wall_times, docs_exam, keys_exam = [], [], [], []

    for _ in range(repeats):
        s = explain_stats(filter_q, projection)
        exec_times.append(s["exec_ms"])
        docs_exam.append(s["docs_examined"])
        keys_exam.append(s["keys_examined"])

        wall_times.append(wall_ms(filter_q, projection))

    return {
        "Case": name,
        "Server_exec_ms_median": statistics.median(exec_times),
        "Server_exec_ms_mean": statistics.mean(exec_times),
        "Server_exec_ms_min": min(exec_times),
        "Server_exec_ms_max": max(exec_times),
        "Wall_ms_median": statistics.median(wall_times),
        "Wall_ms_mean": statistics.mean(wall_times),
        "Wall_ms_min": min(wall_times),
        "Wall_ms_max": max(wall_times),
        "Docs_examined_median": statistics.median(docs_exam),
        "Keys_examined_median": statistics.median(keys_exam),
    }

#Run each configuration
reset_data = False
N_DOCS = 100000
def run():
    if reset_data:
        load_data(N_DOCS)
    else:
        ensure_data(N_DOCS)

    Q = {"department": "IT"}
    results = []

    # Case 0: Baseline (no index)
    col.drop_indexes()
    results.append(bench_case("Baseline (no index)", Q))

    # Case 1: Single-field index
    col.drop_indexes()
    col.create_index([("department", 1)])
    results.append(bench_case("Index {department:1}", Q))

    # Case 2: Covered query (compound index + projection)
    col.drop_indexes()
    col.create_index([("department", 1), ("employeeId", 1)])
    proj = {"employeeId": 1, "_id": 0}
    results.append(bench_case("Covered query (dept+employeeId index + projection)", Q, projection=proj))

    # Case 3: Partial index (only IT docs indexed)
    col.drop_indexes()
    col.create_index([("department", 1)], partialFilterExpression={"department": "IT"})
    results.append(bench_case("Partial index (department='IT' only)", Q))

    print("\n===== RESULTS (copy into report) =====")
    for r in results:
        print(r)

    #Exporting results
    try:
        import pandas as pd
        df = pd.DataFrame(results)
        df.to_csv("atlas_results.csv", index=False)
        print("\n✅ Saved: atlas_results.csv")
    except Exception as e:
        print("\n(Info) CSV export skipped:", e)

run()

