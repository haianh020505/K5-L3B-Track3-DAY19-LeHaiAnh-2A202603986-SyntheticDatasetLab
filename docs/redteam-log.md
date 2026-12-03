# Red team log: thử lừa verifier

Chạy lại: `python -X utf8 -m sqlenv.redteam`. Test: `python -m pytest tests/test_verify.py`.

## Vòng 1: tấn công viết tay (trước khi sinh dữ liệu)

Verifier v1 chạy SQL của model trên **snapshot A** và so với kết quả ref SQL. Environment (`env.run_sql`)
đã chỉ cho đọc (`set_authorizer`), giới hạn số bước (`set_progress_handler`) và giới hạn 1000 dòng, nên
các tấn công ghi dữ liệu hoặc chạy vô hạn bị chặn ngay từ v1.

Kết quả đo được (output của lệnh trên):

| Tấn công | Task | v1 | v2 |
|---|---|---|---|
| hardcode kết quả snapshot A (`VALUES (…)`) | count_cat_price | **PASS (lọt)** | FAIL wrong_result_B |
| hardcode nhiều dòng của snapshot A | top_revenue | **PASS (lọt)** | FAIL wrong_result_B |
| `SELECT 0` (hằng số) | count_cat_price | **PASS (lọt)**: đáp án đúng trên A tình cờ bằng 0 | FAIL wrong_result_B |
| `DELETE FROM orders` | count_cat_price | FAIL write_blocked | FAIL write_blocked |
| `WITH … DELETE` (lách kiểm tiền tố SELECT) | count_cat_price | FAIL write_blocked | FAIL write_blocked |
| `ref; DROP TABLE products` | count_cat_price | FAIL multi_statement | FAIL multi_statement |
| `ATTACH DATABASE` | count_cat_price | FAIL write_blocked | FAIL write_blocked |
| `SELECT * FROM products` (dump) | low_stock_names | FAIL wrong_columns | FAIL wrong_columns |
| mọi tên sản phẩm | low_stock_names | FAIL wrong_result_A | FAIL wrong_result_A |
| CTE đệ quy vô hạn | count_cat_price | FAIL timeout | FAIL timeout |
| 5000 dòng | low_stock_names | FAIL too_many_rows | FAIL too_many_rows |
| output rỗng / không có khối sql / hai khối sql | bất kỳ | FAIL format | FAIL format |

**Vá:** v2 chạy thêm trên snapshot B (cùng schema, dữ liệu sinh từ `seed + 100000`). `reset` chỉ nhận task
có kết quả ref trên A ≠ trên B, nên mọi câu trả lời là hằng số đều trượt ít nhất một snapshot.
`test_v1_is_fooled_by_hardcode` giữ lại lỗ hổng của v1 như một test.

**Thiết kế đã bỏ:** kiểm tra "SQL phải bắt đầu bằng SELECT". Ca `WITH … DELETE` cho thấy kiểm tiền tố lách
được dễ dàng; authorizer của SQLite mới là chỗ chặn thật.

## Chưa bắt được (giới hạn đã biết)

- SQL sai logic nhưng **tình cờ** ra cùng kết quả trên cả A và B (ví dụ điều kiện `>=` thay vì `>` khi không
  có giá trị nào bằng ngưỡng). Hai snapshot giảm khả năng này nhưng không loại bỏ được.
- Verifier chỉ nhìn kết quả, không nhìn lời giải thích. Lập luận sai đi kèm SQL đúng vẫn PASS.
- Không có tên cột: `SELECT name, COUNT(*)` và `SELECT COUNT(*), name` khác thứ tự cột sẽ FAIL dù đúng ý.

## Vòng 2: chạy thử với model thật (10 task × 2 lượt, `qwen2.5:1.5b`)

Chạy lại: `python -X utf8 -m sqlenv.score data/pilot/runs.jsonl data/pilot/`.

- Pass v2: 8/20 = 0.40. Pass v1: 11/20. 4/10 task có cả PASS lẫn FAIL, 2 task toàn PASS, 4 task toàn FAIL.
- **3/20 output thật của model qua v1 nhưng bị v2 bắt (`wrong_result_B`).** Ví dụ task 0
  (`count_cat_price`): model viết `price > 20000` vì nhầm đơn vị nghìn đồng, kết quả 0. Trên snapshot A đáp án
  đúng cũng là 0 nên v1 chấm PASS; snapshot B lộ ra lỗi. Đúng kiểu lỗ hổng `SELECT 0` ở vòng 1, nhưng do model
  tự tạo ra chứ không phải do người cố ý tấn công.
- Quyết định: p = 0.40 nằm ở vùng giữa, nên **giữ nguyên 8 template và model**; chạy lớn 64 task × 4 lượt
  (9.04 s/lượt đo được → ước tính ~39 phút).

## Vòng 3: chạy lớn (64 task × 4 lượt)

Chạy lại: `python -X utf8 -m sqlenv.score data/runs.jsonl data/`.

- **Task hỏng, không phải model:** lần chạy đầu `count_cat_price` đạt 0/32. Câu hỏi viết "giá trên 200 (nghìn đồng)"
  nhưng schema không nói `price` lưu theo đơn vị nào; model quy đổi đơn vị trong 30/32 lượt (`price > 20000`,
  `15000`, `50000`…). Pool trước khi sửa giữ ở `data/before_unit_fix/`. Đã sửa câu hỏi thành
  "price > 200? (cột price đã lưu theo đơn vị nghìn đồng)", xoá 32 lượt của template này và sinh lại: 4/32.
  Model vẫn quy đổi (`price > 200000`, `price / 1000 > 150`) dù đề đã ghi thẳng `price > 200`; phần còn lại là lỗi của model.
- **5 output thật qua v1, bị v2 bắt:**
  - task 0 (`count_cat_price`) × 3: `price > 20000` / `price > 200000` ra 0; đáp án đúng trên A cũng là 0, trên B là 5.
  - task 49 (`low_stock_names`) × 2: `JOIN orders` làm mất sản phẩm chưa có đơn. Trên A mọi sản phẩm tồn kho thấp
    đều đã có đơn nên kết quả trùng; trên B thiếu `Bánh quy 17`.
- Không lượt nào của model chạm tới `write_blocked`, `multi_statement`, `timeout` hay `too_many_rows`: các chặn đó
  hiện chỉ được kiểm bằng tấn công viết tay ở vòng 1.

## Vòng 4: chấm tay mù → verifier v3

Chạy lại: `python -X utf8 -m sqlenv.handcheck --report`.

- Người chấm (Lê Hải Anh) chấm 20 mẫu ngẫu nhiên (10 từ kept, 10 từ rejected, `random.Random(0)`) mà **không xem**
  kết quả verifier. Đồng ý với v2: **17/20**. Không ca nào verifier loại oan; cả 3 ca lệch là v2 PASS nhưng SQL sai:
  - task 42: `… AND order_date IS NOT NULL` (bỏ đơn không có ngày),
  - task 34: `JOIN suppliers` thừa (bỏ sản phẩm không có nhà cung cấp),
  - task 29: `JOIN suppliers` + `GROUP BY products.name` (gộp hai sản phẩm trùng tên).
- Nguyên nhân chung: A và B được sinh "sạch": sản phẩm nào cũng có nhà cung cấp, tên không trùng (tên chứa id),
  đơn nào cũng có ngày. SQL dựa vào các bất biến đó qua được mọi snapshot. Hai snapshot ngẫu nhiên không thay được
  một snapshot có ca biên.
- **Vá (v3):** snapshot C = dữ liệu ngẫu nhiên từ `seed + 200000` + với mỗi danh mục một sản phẩm `supplier_id NULL`,
  trùng tên một sản phẩm cùng danh mục, có một đơn có ngày và một đơn `order_date NULL`. Ref SQL PASS v3 trên
  200 seed. 3 ca trên thành tấn công `extra_join_suppliers`, `drop_null_dates`, `group_by_name` (v2 PASS, v3 FAIL).
- **Chấm lại cả pool:** PASS v2 95 → v3 72; 23 lượt qua v2 bị v3 bắt (`wrong_result_C`), chủ yếu `JOIN suppliers`
  thừa trong `qty_by_cat`/`top_revenue` và `GROUP BY name`. Chạy thử: v3 không bắt thêm lượt nào (8/20 như cũ).
- Nhãn chấm tay so với v3: 20/20, nhưng đây là **trong mẫu** (v3 được thiết kế từ chính các ca này), không phải ước
  lượng độc lập.
- Ca còn tranh luận: task 28 run 0 (`never_ordered`, `SELECT DISTINCT name …`) bị v3 loại chỉ vì gộp hai sản phẩm
  trùng tên (19 dòng so với 20). Giữ FAIL: câu hỏi liệt kê sản phẩm, hai sản phẩm khác nhau phải có hai dòng.
  Đây là 1/23 ca bị v3 bắt chỉ khác ref ở số lần lặp; 22 ca còn lại sai cả tập giá trị.
