# 🛒 Hệ Thống Quản Lý Bán Hàng

Hệ thống quản lý bán hàng đầy đủ tính năng, tương tự KiotViet, được xây dựng bằng Python Flask.

## ✨ Tính năng chính

### 1. 👥 Quản lý người dùng & phân quyền
- Đăng nhập / đăng xuất / đổi mật khẩu
- 4 vai trò: Admin, Quản lý, Bán hàng, Kho
- Phân quyền chi tiết theo chức năng
- Khóa / mở tài khoản

### 2. 📦 Quản lý sản phẩm
- Thêm / sửa / xóa sản phẩm
- Phân loại theo danh mục
- Nhiều mức giá: Giá bán, Giá sỉ, Giá VIP
- Hỗ trợ mã vạch (Barcode)
- Upload hình ảnh sản phẩm

### 3. 🏭 Quản lý kho hàng
- Nhập kho / Xuất kho
- Kiểm kho / Điều chỉnh
- Cảnh báo tồn kho thấp
- Lịch sử nhập xuất

### 4. 👨‍👩‍👧‍👦 Quản lý khách hàng
- Thêm / sửa / xóa khách hàng
- Phân loại: Thường / Thân thiết / VIP
- Tích điểm, chiết khấu theo hạng
- Quản lý công nợ

### 5. 🛒 Lên đơn bán hàng (Chức năng cốt lõi)
- Giao diện bán hàng nhanh
- Quét mã vạch
- Tìm kiếm sản phẩm real-time
- Tự động tính tiền, giảm giá, thuế
- Thanh toán: Tiền mặt / Chuyển khoản / Ghi nợ
- In hóa đơn / Xuất PDF

### 6. 💰 Quản lý thu chi
- Tạo phiếu thu / phiếu chi
- Phân loại thu chi
- Sổ quỹ

### 7. 📊 Báo cáo & thống kê
- Doanh thu theo ngày/tháng/năm
- Lợi nhuận
- Sản phẩm bán chạy
- Khách hàng mua nhiều
- Tồn kho
- Biểu đồ trực quan
- Xuất Excel / PDF

### 8. ⚙️ Cài đặt hệ thống
- Thông tin cửa hàng
- Cấu hình thuế VAT
- Cho phép bán âm kho
- Sao lưu dữ liệu

## 🚀 Cài đặt

### Yêu cầu hệ thống
- Python 3.8+
- pip

### Các bước cài đặt

```bash
# 1. Clone hoặc giải nén dự án
cd sales_management

# 2. Tạo virtual environment (khuyến nghị)
python -m venv venv
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 3. Cài đặt dependencies
pip install -r requirements.txt

# 4. Chạy ứng dụng
python app.py
```

### Truy cập
- URL: http://localhost:5000
- Tài khoản mặc định: **admin** / **admin123**

## 📁 Cấu trúc dự án

```
sales_management/
├── app.py              # File chính
├── config.py           # Cấu hình
├── models.py           # Database models
├── utils.py            # Tiện ích
├── requirements.txt    # Dependencies
├── routes/             # Các route/controller
│   ├── auth.py
│   ├── main.py
│   ├── products.py
│   ├── customers.py
│   ├── orders.py
│   ├── inventory.py
│   ├── transactions.py
│   ├── reports.py
│   ├── settings.py
│   └── api.py
├── templates/          # Giao diện HTML
│   ├── base.html
│   ├── auth/
│   ├── main/
│   ├── products/
│   ├── customers/
│   ├── orders/
│   ├── inventory/
│   ├── transactions/
│   ├── reports/
│   ├── settings/
│   └── errors/
└── static/             # CSS, JS, Images
    ├── css/
    ├── js/
    └── uploads/
```

## 🔧 Công nghệ sử dụng

- **Backend**: Python Flask
- **Database**: SQLite (SQLAlchemy ORM)
- **Frontend**: HTML, CSS, JavaScript
- **UI Framework**: Bootstrap 5
- **Charts**: Chart.js
- **Icons**: Bootstrap Icons
- **PDF**: ReportLab
- **Excel**: OpenPyXL

## 📝 Ghi chú

- Database sẽ tự động được tạo khi chạy lần đầu
- File uploads được lưu trong `static/uploads/`
- Có thể đổi database sang MySQL/PostgreSQL trong `config.py`

## 🔒 Bảo mật

- Mật khẩu được hash bằng Werkzeug
- Session-based authentication với Flask-Login
- Phân quyền theo vai trò

## 📞 Hỗ trợ

Nếu gặp vấn đề, hãy kiểm tra:
1. Python version >= 3.8
2. Đã cài đầy đủ requirements
3. Port 5000 chưa bị sử dụng

---
Developed with ❤️ using Python Flask
