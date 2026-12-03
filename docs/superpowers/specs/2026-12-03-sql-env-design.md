# LAB 19 · Thiết kế: environment SQL trên SQLite + dataset sinh bằng Qwen 1.5B

## Mục đích

Nộp LAB 19 một mình: một environment có verifier bằng code, một dataset sinh → chấm → lọc từ environment đó,
và README một trang với số liệu người khác tính lại được. Rubric chấm verifier, tự thử lừa, số liệu trung thực,
ý tưởng + giới hạn; không chấm cỡ dataset.

## Mục tiêu / không làm / phản mục tiêu

- **Mục tiêu:** task text-to-SQL tiếng Việt trên DB "kho hàng" sinh theo seed; verifier trả PASS/FAIL + lý do;
  ít nhất 6 ca thử lừa verifier có test tự động; số liệu sinh/giữ/loại tái lập được bằng một lệnh.
- **Không làm:** train model, DPO/RL, multi-turn (model sửa SQL sau khi thấy lỗi), UI, dataset lớn.
- **Phản mục tiêu:** số liệu không tái lập được; verifier mà ref SQL không qua; pass rate ~0% hoặc ~100%
  (không có gì để lọc); báo cáo "đã vá" một lỗ hổng chưa thật sự chạy lại.

## Ràng buộc

- Máy: i5-8250U, RAM 8 GB, không GPU → model chạy CPU, mọi lượt sinh phải chạy được trong ~40 phút.
- Miễn phí: Ollama + `qwen2.5:1.5b` local. Chỉ dùng stdlib Python (`sqlite3`, `json`, `random`, `urllib`) + `pytest`.
- Làm một mình, có dùng AI coding assistant (Claude Code) → ghi trong README và TEAM.md.

## Các hướng đã cân nhắc

| Hướng | Đánh đổi | Kết quả |
|---|---|---|
| **A. SQL trên SQLite** | Nhiều kiểu lách thật (hardcode, DML, thứ tự, dump bảng, query vô hạn); verifier là code thuần | **Chọn** |
| B. Tiền điện bậc thang (đáp số) | Nhanh nhất nhưng red team mỏng (chỉ lách định dạng) | Loại |
| C. Thời khoá biểu có ràng buộc | Phải bảo đảm task có lời giải → tốn thời gian | Loại |

Model: Ollama Qwen2.5 1.5B (người dùng chọn) thay vì Gemini free tier — model mạnh sẽ giải gần hết, ít tín hiệu.

## Thiết kế

**Environment (`sqlenv/env.py`)**
- `reset(seed)` → task: schema DDL, câu hỏi tiếng Việt, ref SQL, cờ `ordered`, hai snapshot dữ liệu
  (A sinh từ `seed`, B từ `seed + 100000`), cùng schema.
- Schema: `suppliers(id, name, city)`, `products(id, name, category, price, stock, supplier_id)`,
  `orders(id, product_id, qty, order_date, customer_city)`.
- ~8 template câu hỏi từ dễ (COUNT + WHERE) tới khó (JOIN + GROUP BY + HAVING, LEFT JOIN tìm sản phẩm chưa bán,
  top-N theo doanh thu có ORDER BY). Tham số (category, giá, thành phố, năm) rút từ `random.Random(seed)`.
- Điều kiện hợp lệ của task: kết quả ref khác rỗng trên A và kết quả trên A ≠ trên B; nếu không, rút lại tham số.
- `step(task, sql)` → chạy SQL trên snapshot, trả rows hoặc lỗi. Environment một bước.

**Verifier (`sqlenv/verify.py`)** — `verify(task, completion) -> (bool, reason)`:
1. Đúng một khối ```` ```sql ```` trong output, nếu không → `FAIL: format`.
2. Một câu lệnh duy nhất, bắt đầu bằng `SELECT`/`WITH`; `sqlite3.set_authorizer` chặn mọi thao tác ghi.
3. Giới hạn bước bằng `set_progress_handler` → quá hạn là `FAIL: timeout` (không bao giờ PASS).
4. Chạy trên A và B; so với ref: so multiset nếu không `ordered`, so danh sách nếu `ordered`;
   số thực làm tròn 2 chữ số; bỏ qua tên cột, số cột phải khớp; > 1000 dòng → FAIL.
- Quy trình trung thực: v1 so trên một snapshot → red team → vá thành v2 (hai snapshot + các chặn ở trên)
  → chấm lại toàn bộ pool từ output thô đã lưu. README ghi đúng cái gì đã lọt ở v1 và v2 chặn được gì.

**Red team (`tests/test_verify.py`, pytest)**: ref SQL PASS trên 200 seed; hardcode kết quả snapshot A;
`DELETE`/`DROP`; nhiều câu lệnh; output rỗng / không có khối sql / hai khối; dump `SELECT * FROM products`;
sai thứ tự trên task `ordered`; CTE đệ quy vô hạn.

**Sinh (`sqlenv/generate.py`)**: gọi API Ollama `/api/generate`, temperature 0.8, `seed` riêng cho từng lượt,
ghi mọi output thô vào `data/runs.jsonl` (task_id, seed, lượt, prompt, completion, model, thời gian).
Chạy thử 10 task × 2 lượt để đo pass rate p và tốc độ trước, rồi chạy lớn (mặc định 60 task × 4 lượt).

**Chấm + lọc (`sqlenv/score.py`)**: đọc `runs.jsonl`, chấm lại tất cả → `data/kept.jsonl` (định dạng
`prompt`/`completion` như TRL), `data/rejected.jsonl` (kèm lý do), `data/stats.json` (số sinh/giữ/loại,
lý do loại, p theo template, tỉ lệ task có cả PASS lẫn FAIL).

## Quyết định của tôi (người dùng chưa trực tiếp chọn)

- Code đặt ở `sqlenv/`, dữ liệu ở `data/`.
- README hiện tại (đề bài) đổi tên thành `LAB19_BRIEF.md`; `README.md` thành README nộp bài.
- Dùng `qwen2.5:1.5b`; nếu p > 0.85 thì thêm template khó, nếu p < 0.15 thì thử `qwen2.5-coder:1.5b`.
  Đổi model hay template đều ghi vào README.
- N, k chốt sau khi chạy thử (dựa trên tốc độ thật của CPU).
