# LAB 19 · Text-to-SQL tiếng Việt có verifier · Lê Hải Anh (L3B, làm một mình)

Đề bài gốc: [LAB19_BRIEF.md](LAB19_BRIEF.md) · Cách chấm: [RUBRIC.md](RUBRIC.md) · Nhóm: [TEAM.md](TEAM.md)

## Task và environment

Model nhận schema của một DB SQLite "kho hàng" (`suppliers`, `products`, `orders`) và một câu hỏi tiếng Việt,
rồi trả về một câu SQL. Code tự biết đúng sai bằng cách chạy SQL đó, nên không cần người chấm.

- `reset(seed)` ([sqlenv/env.py](sqlenv/env.py)) chọn 1 trong 8 template (`seed % 8`, từ `COUNT + WHERE` tới
  `JOIN + GROUP BY + HAVING`, `LEFT JOIN`/`NOT IN`, top-N có thứ tự) và rút tham số từ `random.Random(seed)`.
- Mỗi task có **hai snapshot** dữ liệu cùng schema: A sinh từ `seed`, B từ `seed + 100000`.
  Task chỉ hợp lệ khi đáp án ref khác rỗng và khác nhau giữa A và B.
- `step(task, sql, snapshot)` chạy SQL trên snapshot đó: chỉ cho đọc (`set_authorizer`), giới hạn ~1 triệu bước
  máy ảo (`set_progress_handler`), tối đa 1000 dòng.

## Verifier kiểm gì ([sqlenv/verify.py](sqlenv/verify.py))

`verify(task, completion) -> (PASS/FAIL, lý do)`: output phải có đúng một khối ```` ```sql ````; SQL chạy được, không ghi,
không quá giới hạn; kết quả khớp ref trên **cả A và B** (đúng thứ tự nếu câu hỏi yêu cầu sắp xếp, không thì so như
multiset; số thực làm tròn 2 chữ số; bỏ qua tên cột). v1 chỉ so trên A.

## Đã thử lừa verifier ([docs/redteam-log.md](docs/redteam-log.md), `python -X utf8 -m sqlenv.redteam`)

11 tấn công viết tay + 3 ca sai định dạng, tất cả nằm trong test. Với v1, **3 ca lọt**: hardcode kết quả của A
(`VALUES …`, một dòng và nhiều dòng) và `SELECT 0` (đáp án đúng trên A tình cờ bằng 0). **Vá:** v2 chạy thêm trên
snapshot B, nên mọi câu trả lời hằng số đều trượt. `DELETE`, `WITH … DELETE`, `; DROP`, `ATTACH`, CTE vô hạn,
5000 dòng, dump bảng đều FAIL ở cả hai bản. Model thật cũng tạo ra đúng kiểu lỗi này: **5 lượt qua v1, bị v2 bắt**
(ví dụ ở dưới).

## Số liệu ([data/stats.json](data/stats.json))

Model `qwen2.5:1.5b` (Q4_K_M, digest `65ec06548149`), Ollama 0.40.19, CPU i5-8250U, temperature 0.8,
seed mỗi lượt = `task_id × 100 + run`, chạy ngày 2026-12-03. Task 0–63, 4 lượt mỗi task.

| | Số |
|---|---|
| Lượt sinh | 256 (64 task × 4) |
| PASS theo v1 / v2 | 100 / 95 (v2: 37%) |
| Qua v1 nhưng bị v2 bắt | 5 |
| **Giữ** (PASS v2, bỏ SQL trùng trong cùng task) | **82** ([data/kept.jsonl](data/kept.jsonl)) |
| Bỏ vì trùng | 13 |
| Loại | 161 ([data/rejected.jsonl](data/rejected.jsonl), có lý do) |
| Lý do loại | `wrong_result_A` 109 · `error` 42 · `wrong_result_B` 5 · `format` 3 · `wrong_columns` 2 |
| Task có cả PASS lẫn FAIL / toàn PASS / toàn FAIL | 44 / 4 / 16 |

PASS theo template (trên 32): `city_having` 26 · `qty_by_cat` 19 · `top_revenue` 14 · `low_stock_names` 13 ·
`supplier_city_products` 10 · `never_ordered` 6 · `count_cat_price` 4 · `avg_price_max_cat` 3.

**Task hỏng tìm ra khi chạy:** lần đầu `count_cat_price` đạt 0/32 vì câu hỏi ghi "(nghìn đồng)" mà không nói cột
`price` lưu theo đơn vị nào, nên model tự quy đổi. Đã sửa câu hỏi và sinh lại riêng 32 lượt đó: 4/32. Pool trước khi
sửa (PASS v2 = 91/256) giữ nguyên ở [data/before_unit_fix/](data/before_unit_fix/).

## Vài mẫu bị loại

- `wrong_result_B`, task 49 ("tên sản phẩm có tồn kho dưới 10"): `SELECT DISTINCT p.name FROM products p JOIN orders o …`.
  `JOIN orders` làm mất sản phẩm chưa có đơn nào. Trên A kết quả tình cờ đúng; trên B thiếu `Bánh quy 17`. v1 cho qua.
- `error: no such function: YEAR` (14 lượt), ví dụ task 4: model dùng hàm của MySQL dù prompt ghi SQLite.
- `format`, task 31: model giải thích từng bước bằng lời và không đưa khối ```` ```sql ```` nào.

## Giới hạn

- Hai snapshot không chứng minh được SQL đúng: SQL sai mà tình cờ khớp cả A và B vẫn PASS.
- Không có tên cột: trả đúng dữ liệu nhưng khác thứ tự cột sẽ FAIL.
- Environment chỉ có một bước: model không được xem lỗi rồi sửa lại.
- Câu hỏi sinh từ 8 template nên ít đa dạng; chỉ dùng một model, một temperature.
- Chưa ai chấm tay để đối chiếu với verifier.
- Các chặn ghi, timeout, giới hạn dòng chỉ được kiểm bằng tấn công viết tay, vì model không lượt nào chạm tới.

## Chạy lại

```bash
python -m pytest tests -q                                      # 37 test: env, verifier, red team, generate, score
python -X utf8 -m sqlenv.redteam                               # bảng tấn công v1/v2
ollama pull qwen2.5:1.5b
python -X utf8 -m sqlenv.generate --n 64 --k 4 --out data/runs.jsonl   # chạy lại thì làm tiếp phần còn thiếu
python -X utf8 -m sqlenv.score data/runs.jsonl data/           # ra kept/rejected/stats.json
```

Chấm lại `data/runs.jsonl` đã có không cần Ollama. Sinh lại từ đầu có thể ra output khác một chút vì suy luận LLM
không hoàn toàn tất định.

**AI coding assistant:** dùng Claude Code để viết code, test và nháp README. Mọi con số và bảng red team ở trên
đều do các lệnh trong mục này in ra, không có số nào nhập tay.
