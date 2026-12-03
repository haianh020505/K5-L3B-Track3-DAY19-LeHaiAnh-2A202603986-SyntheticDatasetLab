# LAB 19 · Text-to-SQL tiếng Việt có verifier


## Task và environment

Model nhận schema của một DB SQLite "kho hàng" (`suppliers`, `products`, `orders`) và một câu hỏi tiếng Việt,
rồi trả về một câu SQL. Code tự biết đúng sai bằng cách chạy SQL đó, nên không cần người chấm.

- `reset(seed)` ([sqlenv/env.py](sqlenv/env.py)) chọn 1 trong 8 template (`seed % 8`, từ `COUNT + WHERE` tới
  `JOIN + GROUP BY + HAVING`, `LEFT JOIN`/`NOT IN`, top-N có thứ tự) và rút tham số từ `random.Random(seed)`.
- Mỗi task có **ba snapshot** dữ liệu cùng schema: A sinh từ `seed`, B từ `seed + 100000`, C từ `seed + 200000`
  **cộng thêm các dòng biên**: mỗi danh mục có một sản phẩm không có nhà cung cấp, trùng tên với một sản phẩm khác,
  và có một đơn hàng không có ngày. Task chỉ hợp lệ khi đáp án ref khác rỗng và khác nhau giữa A và B.
- `step(task, sql, snapshot)` chạy SQL trên snapshot đó: chỉ cho đọc (`set_authorizer`), giới hạn ~1 triệu bước
  máy ảo (`set_progress_handler`), tối đa 1000 dòng.

## Verifier kiểm gì ([sqlenv/verify.py](sqlenv/verify.py))

`verify(task, completion) -> (PASS/FAIL, lý do)`: output phải có đúng một khối ```` ```sql ````; SQL chạy được, không ghi,
không quá giới hạn; kết quả khớp ref trên **cả A, B và C** (đúng thứ tự nếu câu hỏi yêu cầu sắp xếp, không thì so như
multiset; số thực làm tròn 2 chữ số; bỏ qua tên cột). Các bản cũ vẫn chạy được: v1 chỉ so trên A, v2 so trên A và B.

## Đã thử lừa verifier ([docs/redteam-log.md](docs/redteam-log.md), `python -X utf8 -m sqlenv.redteam`)

14 tấn công + 3 ca sai định dạng, tất cả nằm trong test.

1. **Tấn công viết tay → v2.** Với v1, 3 ca lọt: hardcode kết quả của A (`VALUES …`) và `SELECT 0` (đáp án đúng
   trên A tình cờ bằng 0). v2 chạy thêm trên snapshot B nên mọi câu trả lời hằng số đều trượt. `DELETE`,
   `WITH … DELETE`, `; DROP`, `ATTACH`, CTE vô hạn, 5000 dòng, dump bảng đều FAIL ở mọi bản.
2. **Chấm tay → v3.** Chấm mù 20 mẫu (10 giữ, 10 loại; không xem kết quả verifier): đồng ý với v2 ở **17/20**.
   Cả 3 ca lệch đều là v2 PASS nhưng SQL sai: `JOIN suppliers` thừa, `AND order_date IS NOT NULL`,
   `GROUP BY products.name`. Chúng chỉ đúng vì A và B luôn "sạch" (sản phẩm nào cũng có nhà cung cấp, tên không trùng,
   đơn nào cũng có ngày). v3 thêm snapshot C có các dòng biên trên; 3 ca này thành 3 tấn công trong test.
   Chấm lại toàn pool: **23 lượt qua v2 bị v3 bắt.**

## Số liệu ([data/stats.json](data/stats.json))

Model `qwen2.5:1.5b` (Q4_K_M, digest `65ec06548149`), Ollama 0.40.19, CPU i5-8250U, temperature 0.8,
seed mỗi lượt = `task_id × 100 + run`, chạy ngày 2026-12-03. Task 0–63, 4 lượt mỗi task.

| | Số |
|---|---|
| Lượt sinh | 256 (64 task × 4) |
| PASS theo v1 / v2 / v3 | 100 / 95 / 72 (v3: 28%) |
| Qua v1 bị v2 bắt / qua v2 bị v3 bắt | 5 / 23 |
| **Giữ** (PASS v3, bỏ SQL trùng trong cùng task) | **63** ([data/kept.jsonl](data/kept.jsonl)) |
| Bỏ vì trùng | 9 |
| Loại | 184 ([data/rejected.jsonl](data/rejected.jsonl), có lý do) |
| Lý do loại | `wrong_result_A` 109 · `error` 42 · `wrong_result_C` 23 · `wrong_result_B` 5 · `format` 3 · `wrong_columns` 2 |
| Task có cả PASS lẫn FAIL / toàn PASS / toàn FAIL | 36 / 2 / 26 |

PASS theo v3, theo template (trên 32): `city_having` 26 · `low_stock_names` 13 · `supplier_city_products` 9 ·
`qty_by_cat` 7 · `never_ordered` 5 · `top_revenue` 5 · `count_cat_price` 4 · `avg_price_max_cat` 3.

**Task hỏng tìm ra khi chạy:** lần đầu `count_cat_price` đạt 0/32 vì câu hỏi ghi "(nghìn đồng)" mà không nói cột
`price` lưu theo đơn vị nào, nên model tự quy đổi. Đã sửa câu hỏi và sinh lại riêng 32 lượt đó: 4/32. Pool trước khi
sửa (PASS v2 = 91/256) giữ ở [data/before_unit_fix/](data/before_unit_fix/).

**Chấm tay** ([data/handcheck.jsonl](data/handcheck.jsonl)): v1 17/20, v2 17/20, v3 20/20. Con số 20/20 **không phải
ước lượng độc lập**: v3 được thiết kế từ chính 3 ca lệch này. Muốn đo độ chính xác của v3 cần chấm một mẫu mới.

## Vài mẫu bị loại

- `wrong_result_C`, task 34: `SELECT SUM(qty) … JOIN suppliers …`. Phép JOIN thừa làm mất đơn hàng của sản phẩm không có
  nhà cung cấp. Trên A và B kết quả đúng; người chấm tay phát hiện, v3 bắt.
- `wrong_result_B`, task 49 ("tên sản phẩm có tồn kho dưới 10"): `JOIN orders` làm mất sản phẩm chưa có đơn nào.
  Trên A kết quả tình cờ đúng; trên B thiếu `Bánh quy 17`. v1 cho qua.
- `error: no such function: YEAR` (14 lượt), ví dụ task 4: model dùng hàm của MySQL dù prompt ghi SQLite.
- `format`, task 31: model giải thích từng bước bằng lời và không đưa khối ```` ```sql ```` nào.

## Giới hạn

- Ba snapshot vẫn không chứng minh được SQL đúng: SQL sai mà tình cờ khớp cả A, B và C vẫn PASS. Snapshot C chỉ có
  các ca biên mà tôi đã nghĩ ra (vòng chấm tay đầu tiên cho thấy luôn còn ca chưa nghĩ ra).
- Có một quyết định chấm còn tranh luận được: 1/23 ca bị v3 bắt (task 28, `SELECT DISTINCT name`) chỉ khác ref ở chỗ
  gộp hai sản phẩm trùng tên. Tôi chấm FAIL vì hai sản phẩm khác nhau thì phải liệt kê cả hai.
- Không có tên cột: trả đúng dữ liệu nhưng khác thứ tự cột sẽ FAIL.
- Environment chỉ có một bước: model không được xem lỗi rồi sửa lại.
- Câu hỏi sinh từ 8 template nên ít đa dạng; chỉ dùng một model, một temperature.
- Các chặn ghi, timeout, giới hạn dòng chỉ được kiểm bằng tấn công viết tay, vì model không lượt nào chạm tới.

## Chạy lại

```bash
python -m pytest tests -q                                      # 50 test: env, verifier, red team, generate, score
python -X utf8 -m sqlenv.redteam                               # bảng tấn công v1/v2/v3
python -X utf8 -m sqlenv.handcheck --report                    # nhãn chấm tay so với v1/v2/v3
ollama pull qwen2.5:1.5b
python -X utf8 -m sqlenv.generate --n 64 --k 4 --out data/runs.jsonl   # chạy lại thì làm tiếp phần còn thiếu
python -X utf8 -m sqlenv.score data/runs.jsonl data/           # ra kept/rejected/stats.json
```

Chấm lại `data/runs.jsonl` đã có không cần Ollama. Sinh lại từ đầu có thể ra output khác một chút vì suy luận LLM
không hoàn toàn tất định.

**AI coding assistant:** dùng Claude Code để viết code, test và nháp README. Mọi con số và bảng red team ở trên
đều do các lệnh trong mục này in ra, không có số nào nhập tay. Phần chấm tay do tôi tự làm.
