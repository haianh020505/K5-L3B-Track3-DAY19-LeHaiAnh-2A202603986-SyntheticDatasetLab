# Team

LAB 19 · Dataset từ environment của bạn. Nhóm 1–3 người · 105 phút trong buổi · nộp 12:45–13:00.

Hai phần: **environment** (task + verifier) và **dataset** (sinh → chấm → lọc). Nộp ba thứ: code, dataset, README một trang. Cách chấm: [RUBRIC.md](RUBRIC.md).

## Thông tin nhóm

- Tên nhóm (`TenNhom`, không dấu, không khoảng trắng): `LeHaiAnh`
- Lớp: `L3B`
- Nơi nộp (repo, notebook hoặc thư mục; hình thức tự do, miễn người khác mở ra và hiểu được): repo này, bắt đầu từ [README.md](README.md)
- Task nhóm chọn: Text-to-SQL tiếng Việt trên DB SQLite "kho hàng" sinh theo seed, verifier chạy SQL trên hai snapshot dữ liệu

## Thành viên

Họ tên đầy đủ và MSSV của mọi thành viên. Nhóm một người chỉ điền dòng 1; nhóm hai người để trống dòng 3.

Vai do nhóm tự chia theo hai phần của lab:

- **Environment:** task, `reset` / action / `step`, chỗ model làm việc.
- **Verifier:** code trả PASS hoặc FAIL kèm lý do, và một ca đã thử lừa verifier (kết quả, và cách vá nếu lách được).
- **Dataset và README:** số lượt sinh, số giữ, vài mẫu bị loại kèm lý do, giới hạn còn thiếu.

| STT | Họ và tên | MSSV | Vai |
| --: | --------- | ---- | --- |
|   1 | Lê Hải Anh | 2A202603986 | Environment, Verifier, Dataset và README (làm một mình) |
|   2 |           |      |     |
|   3 |           |      |     |

## Cá nhân

Mỗi thành viên tự viết một mục bên dưới (chép mẫu, đổi tiêu đề thành họ tên không dấu và MSSV, ví dụ `## NguyenVanAn-20241234`).

## LeHaiAnh-2A202603986

### Phần việc phụ trách

Cả hai phần (làm một mình). Phần 1: `sqlenv/env.py`, `sqlenv/verify.py`, `sqlenv/redteam.py`. Phần 2:
`sqlenv/generate.py`, `sqlenv/score.py`, `data/`. Test: `tests/`.

### Đóng góp cụ thể

Task: text-to-SQL tiếng Việt trên DB SQLite "kho hàng" sinh theo seed, 8 template câu hỏi. Verifier chạy SQL của
model ở chế độ chỉ đọc, có giới hạn bước và số dòng, rồi so với ref SQL trên ba snapshot dữ liệu (snapshot C có ca biên).
Ca đã thử lừa: hardcode kết quả của snapshot A, và `SELECT 0`, đều lọt qua v1 (chỉ so trên A). Đã vá ở v2 bằng
cách so thêm trên snapshot B. Model thật cũng có 5 lượt qua v1 nhưng bị v2 bắt.
Chấm tay mù 20 mẫu: đồng ý với v2 17/20; 3 ca v2 cho qua SQL sai (JOIN thừa, bỏ đơn không ngày, gộp tên trùng).
Đã vá ở v3 bằng snapshot C có ca biên; chấm lại toàn pool, v3 bắt thêm 23 lượt.
Dataset: sinh 256 lượt (64 task × 4) bằng `qwen2.5:1.5b`, giữ 63, bỏ 9 vì trùng, loại 184 (sai kết quả, lỗi SQL,
sai định dạng). Tìm ra một template hỏng (câu hỏi mơ hồ về đơn vị giá, 0/32), đã sửa và sinh lại.
Có dùng AI coding assistant (Claude Code) để viết code, test và nháp README; ghi trong README.

### Bằng chứng

Commit trên nhánh `lab19-sql-env` (đã merge vào `main`): `ecd0cb8` env, `1f80d75` verifier + red team,
`e0e89c4` generate/score, `9fe3ea9` chạy thử, `1a00f5c` pool trước khi sửa đơn vị.
Tính lại số sinh/giữ/loại: `python -X utf8 -m sqlenv.score data/runs.jsonl data/` (không cần Ollama).
Bảng red team: `python -X utf8 -m sqlenv.redteam`. Chấm tay: `data/handcheck.jsonl`,
so lại với verifier bằng `python -X utf8 -m sqlenv.handcheck --report`.
