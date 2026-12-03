"""Text-to-SQL environment: seeded SQLite 'kho hàng' DB, Vietnamese questions, reference SQL.

reset(seed) -> Task; step(task, sql, snapshot) -> (rows, error). One action per episode.
"""
import random
import sqlite3
from dataclasses import dataclass

SCHEMA = """CREATE TABLE suppliers (id INTEGER PRIMARY KEY, name TEXT, city TEXT);
CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT, category TEXT, price INTEGER, stock INTEGER, supplier_id INTEGER REFERENCES suppliers(id));
CREATE TABLE orders (id INTEGER PRIMARY KEY, product_id INTEGER REFERENCES products(id), qty INTEGER, order_date TEXT, customer_city TEXT);"""

CATEGORIES = ["Đồ uống", "Bánh kẹo", "Gia vị", "Đồ gia dụng", "Văn phòng phẩm", "Mỹ phẩm"]
NOUNS = {
    "Đồ uống": ["Trà xanh", "Cà phê", "Nước cam"], "Bánh kẹo": ["Bánh quy", "Kẹo dừa", "Socola"],
    "Gia vị": ["Nước mắm", "Hạt tiêu", "Muối tôm"], "Đồ gia dụng": ["Chảo", "Nồi", "Dao"],
    "Văn phòng phẩm": ["Bút bi", "Vở", "Thước"], "Mỹ phẩm": ["Sữa rửa mặt", "Kem chống nắng", "Son"],
}
CITIES = ["Hà Nội", "Hải Phòng", "Đà Nẵng", "Huế", "TP.HCM"]
SUPPLIERS = ["An Phát", "Bình Minh", "Cát Tường", "Đại Việt", "Hòa Bình", "Kim Long", "Phú Thịnh", "Sao Mai", "Thành Công", "Việt Tiến"]
N_SUPPLIERS, N_PRODUCTS, N_ORDERS = 8, 40, 80
MAX_ROWS = 1000
MAX_STEPS = 100  # progress-handler calls x 10k VM instructions = ~1M instructions, then "timeout"


def build_db(seed: int, edge: bool = False) -> sqlite3.Connection:
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    names = rng.sample(SUPPLIERS, N_SUPPLIERS)
    db.executemany("INSERT INTO suppliers VALUES (?,?,?)",
                   [(i + 1, f"NCC {n}", rng.choice(CITIES)) for i, n in enumerate(names)])
    products = []
    for i in range(1, N_PRODUCTS + 1):
        cat = rng.choice(CATEGORIES)
        products.append((i, f"{rng.choice(NOUNS[cat])} {i}", cat, rng.randint(10, 500),
                         rng.randint(0, 120), rng.randint(1, N_SUPPLIERS)))
    db.executemany("INSERT INTO products VALUES (?,?,?,?,?,?)", products)
    db.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", [
        (i, rng.randint(1, N_PRODUCTS), rng.randint(1, 20),
         f"{rng.choice([2024, 2025])}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}", rng.choice(CITIES))
        for i in range(1, N_ORDERS + 1)])
    if edge:  # snapshot C: rows that clean data never has, so SQL relying on "clean" invariants fails
        oid = N_ORDERS
        for j, cat in enumerate(CATEGORIES):
            pid = N_PRODUCTS + 1 + j
            twin = next((p[1] for p in products if p[2] == cat), f"{NOUNS[cat][0]} {pid}")
            db.execute("INSERT INTO products VALUES (?,?,?,?,?,NULL)", (pid, twin, cat, 500, 5))  # no supplier, duplicate name
            db.executemany("INSERT INTO orders VALUES (?,?,?,?,?)", [
                (oid + 1, pid, 20, f"{rng.choice([2024, 2025])}-06-15", rng.choice(CITIES)),
                (oid + 2, pid, 20, None, rng.choice(CITIES))])  # order without a date
            oid += 2
    db.commit()
    return db


@dataclass(frozen=True)
class Task:
    task_id: int
    template: str
    question: str
    ref_sql: str
    ordered: bool
    seed_a: int
    seed_b: int


# Registry: (name, ordered, make(rng) -> (question, ref_sql)). Easy -> hard.
def _count_cat_price(r):
    c, p = r.choice(CATEGORIES), r.choice([50, 100, 150, 200, 250, 300])
    # v0 said "giá trên {p} (nghìn đồng)" without saying price is stored in nghìn đồng: model scaled it, 0/32 PASS
    return (f"Có bao nhiêu sản phẩm thuộc danh mục '{c}' có price > {p}? (cột price đã lưu theo đơn vị nghìn đồng)",
            f"SELECT COUNT(*) FROM products WHERE category = '{c}' AND price > {p}")


def _low_stock_names(r):
    s = r.choice([10, 15, 20, 25, 30])
    return (f"Liệt kê tên các sản phẩm có tồn kho (stock) dưới {s}, sắp xếp theo tên tăng dần.",
            f"SELECT name FROM products WHERE stock < {s} ORDER BY name")


def _qty_by_cat(r):
    c = r.choice(CATEGORIES)
    return (f"Tổng số lượng (qty) đã được đặt của các sản phẩm thuộc danh mục '{c}' là bao nhiêu?",
            f"SELECT SUM(o.qty) FROM orders o JOIN products p ON p.id = o.product_id WHERE p.category = '{c}'")


def _supplier_city_products(r):
    city = r.choice(CITIES)
    return (f"Với mỗi nhà cung cấp ở {city} có ít nhất một sản phẩm, cho biết tên nhà cung cấp và số sản phẩm của họ.",
            f"SELECT s.name, COUNT(*) FROM suppliers s JOIN products p ON p.supplier_id = s.id "
            f"WHERE s.city = '{city}' GROUP BY s.id")


def _never_ordered(r):
    y = r.choice([2024, 2025])
    return (f"Liệt kê tên các sản phẩm không có đơn hàng nào trong năm {y} (order_date dạng YYYY-MM-DD).",
            f"SELECT name FROM products WHERE id NOT IN "
            f"(SELECT product_id FROM orders WHERE substr(order_date, 1, 4) = '{y}')")


def _top_revenue(r):
    n = r.choice([3, 5])
    return (f"Liệt kê {n} sản phẩm có doanh thu cao nhất, với doanh thu = tổng qty × price trên mọi đơn hàng. "
            f"Trả về tên và doanh thu, sắp giảm dần theo doanh thu; nếu bằng nhau thì theo tên tăng dần.",
            f"SELECT p.name, SUM(o.qty * p.price) AS rev FROM orders o JOIN products p ON p.id = o.product_id "
            f"GROUP BY p.id ORDER BY rev DESC, p.name LIMIT {n}")


def _city_having(r):
    y, q = r.choice([2024, 2025]), r.choice([60, 80, 100])
    return (f"Những thành phố khách hàng (customer_city) nào có tổng số lượng (qty) đặt trong năm {y} lớn hơn {q}? "
            f"Trả về tên thành phố và tổng số lượng.",
            f"SELECT customer_city, SUM(qty) FROM orders WHERE substr(order_date, 1, 4) = '{y}' "
            f"GROUP BY customer_city HAVING SUM(qty) > {q}")


def _avg_price_max_cat(r):
    s = r.choice([0, 10, 20, 30])
    return (f"Chỉ xét các sản phẩm có tồn kho lớn hơn {s}: danh mục nào có giá trung bình cao nhất? "
            f"Trả về tên danh mục và giá trung bình.",
            f"SELECT category, AVG(price) FROM products WHERE stock > {s} "
            f"GROUP BY category ORDER BY AVG(price) DESC LIMIT 1")


TEMPLATES = [
    ("count_cat_price", False, _count_cat_price),
    ("low_stock_names", True, _low_stock_names),
    ("qty_by_cat", False, _qty_by_cat),
    ("supplier_city_products", False, _supplier_city_products),
    ("never_ordered", False, _never_ordered),
    ("top_revenue", True, _top_revenue),
    ("city_having", False, _city_having),
    ("avg_price_max_cat", False, _avg_price_max_cat),
]
TEMPLATES_NAMES = [t[0] for t in TEMPLATES]


def _read_only(action, *_):
    ok = (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE)
    return sqlite3.SQLITE_OK if action in ok else sqlite3.SQLITE_DENY


def run_sql(seed: int, sql: str, edge: bool = False):
    """Execute on a fresh snapshot: read-only, step-limited, row-capped. -> (rows, error)."""
    db = build_db(seed, edge)
    db.set_authorizer(_read_only)
    ticks = [0]

    def tick():
        ticks[0] += 1
        return ticks[0] > MAX_STEPS
    db.set_progress_handler(tick, 10_000)
    try:
        rows = db.execute(sql).fetchmany(MAX_ROWS + 1)
    except sqlite3.OperationalError as e:
        return None, "timeout" if "interrupted" in str(e) else str(e)
    except (sqlite3.Error, sqlite3.Warning, ValueError) as e:  # Warning: >1 statement; ValueError: NUL in SQL
        return None, str(e)
    finally:
        db.close()
    return rows, None


def step(task: Task, sql: str, snapshot: str = "A"):
    """Snapshots A and B are clean random data; C (seed + 200000) adds edge-case rows."""
    if snapshot == "C":
        return run_sql(task.seed_a + 200000, sql, edge=True)
    return run_sql(task.seed_a if snapshot == "A" else task.seed_b, sql)


def reset(seed: int) -> Task:
    name, ordered, make = TEMPLATES[seed % len(TEMPLATES)]
    rng = random.Random(seed)
    for _ in range(50):
        question, sql = make(rng)
        t = Task(seed, name, question, sql, ordered, seed, seed + 100000)
        a, _ = step(t, sql, "A")
        b, _ = step(t, sql, "B")
        # valid task: non-trivial answer on A, and A != B so hardcoding the A answer cannot pass
        if a and any(v is not None for v in a[0]) and a != b:
            return t
    raise ValueError(f"no valid task for seed {seed}")


def prompt(task: Task) -> str:
    return (f"Cho cơ sở dữ liệu SQLite với schema sau:\n\n{SCHEMA}\n\n"
            f"Câu hỏi: {task.question}\n\n"
            "Hãy viết đúng một câu truy vấn SQLite (SELECT) trả lời câu hỏi. "
            "Đặt câu truy vấn trong đúng một khối ```sql ... ```.")
