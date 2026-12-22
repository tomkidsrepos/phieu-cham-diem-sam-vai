# App Chấm Điểm Thực Hành Sắm Vai (BVĐK Phủ Diễn)

Ứng dụng web chấm điểm trực tuyến trên điện thoại qua mã QR, hỗ trợ nhiều người chấm đồng thời, tự động tổng hợp điểm, xếp hạng theo **Tổng điểm & Số tích kiểm tra nhanh**, lưu trữ dữ liệu bằng **SQLite (`.db`)**, và xuất báo cáo Excel (`.xlsx`) / CSV.

## 1. Tính năng chính
- **Form chấm điểm tối ưu cho điện thoại (`/`):**
  - Đầy đủ thông tin: *Nhóm/Khoa phòng, Ngày đánh giá, Tình huống số (1–5), Người chấm, Đại diện nhóm thực hành*.
  - Bảng điểm Công thức giao tiếp 5 bước (tổng 100 điểm) kèm thanh trượt, nút chọn nhanh và ô nhận xét từng bước.
  - Tự động tính tổng điểm và xếp loại (*Xuất sắc ≥ 85đ, Đạt 70–84đ, Cần luyện lại < 70đ*).
  - 4 mục kiểm tra nhanh phi ngôn ngữ & xử lý tình huống (đánh dấu ✓).
  - Nhận xét tổng hợp: *Điểm mạnh cần phát huy* & *Điểm cần điều chỉnh*.
- **Trang Quản trị & Mã QR (`/admin`):**
  - Tự động nhận diện IP mạng nội bộ (LAN) và tạo **Mã QR** (hỗ trợ gắn sẵn Tình huống / Khoa phòng vào QR, tải file ảnh `.svg`).
  - **Bảng xếp hạng trực tiếp:** Xếp hạng theo `Tổng điểm` giảm dần, nếu bằng điểm xét tiếp `Số tích kiểm tra nhanh (x/4)`.
  - **Xuất báo cáo:** Xuất Excel tổng hợp (`.xlsx`), Excel chi tiết (`.xlsx`), CSV (`.csv`), và tải file database (`data/cham_diem.db`).

## 2. Cách chạy trên Mạng nội bộ (LAN)
1. Cài Python 3.10+ trên máy tính làm máy chủ.
2. Nhấn đúp vào file `start.bat` (hoặc chạy `pip install -r requirements.txt` rồi `python server.py`).
3. Trình duyệt tự mở trang Quản trị (`http://localhost:8000/admin`).
4. Các điện thoại kết nối **cùng Wi-Fi** chỉ cần quét mã QR trên màn hình để vào chấm điểm đồng thời.

> **Lưu ý Windows Firewall:** Lần đầu chạy, nếu Windows hỏi quyền truy cập mạng cho Python, hãy tích chọn **Private networks** và bấm **Allow access** để các điện thoại trong mạng LAN kết nối được.

## 3. Đưa lên GitHub & Chạy Online
Bạn có thể đẩy toàn bộ thư mục này lên GitHub:
```bash
git init
git add .
git commit -m "Initial commit: App cham diem sam vai"
```
Sau đó kết nối repository GitHub với **Render** / **Railway** / **Koyeb** (lệnh chạy `python server.py`, biến môi trường `PORT` được hỗ trợ sẵn) để chấm qua 4G/Internet từ bất kỳ đâu.
