# Family Money v1.0.8 – Security Update

**Triển khai v1.0.8: đọc [SECURITY_GUIDE.md](SECURITY_GUIDE.md) trước.** Phần README bên dưới mô tả bản v1.0.6/1.0.7 và các nghiệp vụ vẫn được giữ nguyên; cấu hình xác thực và phiên đăng nhập đã được thay thế ở v1.0.8.

> **Nâng cấp frontend v1.0.7 PWA:** xem [PWA_GUIDE.md](PWA_GUIDE.md). Backend/API vẫn là v1.0.6 Firebase Local Secrets, không thay đổi.

# Family Money v1.0.6 — Firebase Cloud Firestore

Chuyển đổi từ bản v1.0.5: frontend HTML/CSS/JS giữ nguyên, FastAPI/JWT giữ API cũ, lưu trữ Firestore thay cho SQLite. Mã nguồn này không cần persistent disk Render. ID số vẫn tương thích với frontend. Các tài khoản mới dùng Argon2; hash bcrypt cũ được hỗ trợ khi nhập dữ liệu.

## 1. Chuẩn bị Firebase

1. Mở https://console.firebase.google.com/ → Add project. Tạo dự án riêng cho Family Money.
2. Firestore Database → Create database → Standard edition / Native mode → database `(default)` → chọn khu vực gần backend (ưu tiên Singapore nếu khả dụng). Chọn production mode.
3. Firestore → Rules → thay bằng nội dung `firestore.rules` trong repo, bấm Publish. Tất cả truy cập từ web/mobile SDK bị chặn; backend dùng service account qua IAM. Không cần bật Firebase Authentication (ứng dụng tiếp tục dùng JWT FastAPI).
4. Project settings → Service accounts → tạo private key JSON. Nên dùng service account riêng chỉ có quyền đọc/ghi Firestore cần thiết (Cloud Datastore User, `roles/datastore.user`) thay vì cấp quyền quản trị rộng. Bảo quản JSON ngoài repository. Không đưa private key vào Git, Cloudflare Pages, hoặc frontend.
5. Lưu Project ID và nội dung JSON để cấu hình backend. Dữ liệu collection được tạo khi đăng ký/nhập dữ liệu; không cần tạo bảng trước.

## 2. Đưa source code lên GitHub

Giải nén ZIP. Tạo repo (ưu tiên private), upload **nội dung bên trong thư mục gốc**, sao cho `render.yaml`, `backend/`, `frontend/`, `firestore.rules` nằm trực tiếp ở root. Không upload `.env`, tệp JSON private key, database cũ, `.venv`.

## 3. Deploy backend trên Render

Mở https://dashboard.render.com/ → New → Blueprint → chọn repository. Render đọc `render.yaml`, điền 3 biến được yêu cầu. Nếu dùng New Web Service thủ công:

| Setting | Value |
|---|---|
| Runtime | Python 3.12 (PYTHON_VERSION=3.12.8) |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements.txt` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Health Check Path | `/health` |
| Instance | Free (có thể sleep), hoặc paid |

Environment variables (chỉ Render):

| Tên | Giá trị |
|---|---|
| `DATABASE_BACKEND` | `firestore` |
| `FIREBASE_PROJECT_ID` | ID dự án Firebase thực |
| `FIREBASE_SERVICE_ACCOUNT_JSON` | Toàn bộ nội dung JSON private key; dán nguyên văn, không bọc thêm dấu nháy trong giao diện Render |
| `SECRET_KEY` | Chuỗi bí mật ngẫu nhiên >=32 ký tự; Blueprint tự sinh |
| `CORS_ORIGINS` | URL frontend HTTPS, ví dụ `https://family-money.pages.dev` (thay bằng URL thật sau khi deploy Pages) |
| `TZ` | `Asia/Ho_Chi_Minh` |

Không cấu hình `DATABASE_URL`, không thêm Disk. Nếu cài thủ công, sinh SECRET_KEY bằng `python -c "import secrets; print(secrets.token_urlsafe(48))"`.

Sau deploy, mở URL Render thực + `/health` (process chạy), `/ready` (đọc thử Firestore), `/docs` (Swagger). `/ready` phải trả `{"status":"ok","database":"firestore"}`. Lỗi 503: kiểm tra project ID, quyền IAM, Firestore API/database và credentials. Khi sửa biến môi trường, redeploy. Giữ SECRET_KEY ổn định để token không mất hiệu lực sau mỗi deploy.

## 4. Deploy frontend trên Cloudflare Pages

Mở https://dash.cloudflare.com/ → Workers & Pages → Create application → Pages → Connect to Git → chọn repo/branch `main`.

| Setting | Value |
|---|---|
| Framework preset | None |
| Root directory | `frontend` |
| Build command | `npm run build` |
| Build output directory | `dist` |
| Environment variable (Production) | `API_URL=https://<tên-backend-thực>.onrender.com` |

`API_URL` chỉ là URL HTTPS công khai, không phải khóa bí mật; không thêm `/api` hoặc `/docs`. Script `frontend/build.mjs` sao chép tệp tĩnh và sinh config JS trong `dist` với URL Render. Build thất bại nếu thiếu API_URL hoặc URL không phải HTTPS origin.

Deploy, lấy URL `*.pages.dev` thật. Quay lại Render → Environment → sửa `CORS_ORIGINS` thành đúng origin đó, không có `/` ở cuối, ví dụ `https://family-money.pages.dev,http://localhost:5500`. Nếu dùng custom domain hoặc preview, thêm origin cụ thể, phân tách dấu phẩy. Redeploy backend. Không dùng `*` cho production.

Nếu muốn upload trực tiếp bằng Pages Direct Upload, chạy `cd frontend`, đặt biến môi trường API_URL và `npm run build`, rồi upload **thư mục dist**. Không upload cả backend. Dùng Node 20+.

## 5. Kiểm tra sau deploy

- Mở `/ready`, kiểm tra trạng thái Firestore.
- Đăng ký 1 tài khoản mới tại Pages, tạo giao dịch, xem trong Firebase Console → Firestore → Data.
- Tạo nhóm, tài khoản thứ hai, thêm thành viên, khai báo số dư, tạo/rút/tất toán sổ tiết kiệm, kiểm tra Nguồn tiền và báo cáo.
- Redeploy hoặc restart Render, đăng nhập lại và xác nhận dữ liệu vẫn còn.
- Kiểm tra bằng tài khoản ngoài nhóm không đọc/sửa dữ liệu nhóm.
- Chỉ dùng dữ liệu thử nghiệm tới khi hoàn tất kiểm tra. Không chạy seed trên dự án production (tài khoản demo có mật khẩu công khai).

## 6. Chạy local với Firestore

Trong `backend`, copy `.env.example` thành `.env`, điền Project ID thật và SECRET_KEY ngẫu nhiên (ít nhất 32 ký tự). Đặt file private key đã tải tại `backend/secrets/secret.json`. Cấu hình `FIREBASE_SERVICE_ACCOUNT_FILE=secrets/secret.json` và để `FIREBASE_SERVICE_ACCOUNT_JSON=''`. Đường dẫn tương đối tính từ thư mục backend. Nếu `FIREBASE_SERVICE_ACCOUNT_JSON` có nội dung thì backend ưu tiên biến này (giữ tương thích Render); JSON sai sẽ báo lỗi, không tự chuyển sang file. Không upload thư mục secrets hoặc file .env. Kiểm tra `/ready` để xác minh Firestore. Chạy `run.bat` (Windows) hoặc `sh run.sh`. Frontend: chạy `run.bat` / `sh run.sh` từ `frontend`, mở http://127.0.0.1:5500. Không cần build frontend khi chạy local, config mặc định là http://127.0.0.1:8000. Có thể dùng `python seed.py --demo-only` trên dự án Firebase thử nghiệm riêng; không dùng trên production.

## 7. Chuyển dữ liệu từ SQLite cũ (tuỳ chọn)

Nếu chưa có dữ liệu cũ, bỏ qua. Không có file DB thật được cung cấp kèm bản này.

- Dừng ghi dữ liệu ở backend cũ; sao lưu DB (bao gồm WAL nếu có; tốt nhất dùng SQLite backup hoặc dừng hẳn backend trước khi sao chép). Dùng một Firebase project đích riêng, trống, chưa có người sử dụng. Tắt backend mới trong lúc nhập.
- Cấu hình `.env` với đúng Firebase đích. Trong backend, chạy thử (không kết nối Firebase, không ghi dữ liệu):

```sh
python import_sqlite.py /path/to/expense_manager.db
```

- Kiểm tra số bản ghi theo collection rồi thực thi:

```sh
python import_sqlite.py /path/to/expense_manager.db --apply --confirm-project YOUR_PROJECT_ID
```

Script chỉ đọc SQLite, không ghi đè document đang tồn tại. Nếu dữ liệu đích không khớp nguồn, dừng trước khi ghi; nếu một lần nhập bị gián đoạn, có thể chạy lại với cùng bản sao DB và những document đã khớp sẽ được bỏ qua. Nhập theo batch, không phải giao dịch nguyên tử cho toàn bộ DB. Giữ ID, liên kết, hash mật khẩu, ngày giao dịch và dữ liệu tài chính; trường manager_id thiếu được gán owner_id. Không tự suy ra ngày tất toán bị thiếu trong DB cũ. Sau đó kiểm tra số lượng, tài khoản cũ, số dư và báo cáo trước khi đổi traffic. Giữ bản sao SQLite để rollback. Không lưu DB hoặc JSON bí mật trong Git.

## 8. Cấu trúc Firestore và giao dịch

12 collection: `users`, `groups`, `group_members`, `join_requests`, `categories`, `transactions`, `savings`, `saving_movements`, `loans`, `financial_goals`, `audit_logs`, `cash_snapshots`. `_family_money_meta/write_guard` là document kỹ thuật dùng điều phối ghi. Ngày lưu dạng ISO; số tiền vẫn VND như API cũ. ID ngẫu nhiên 52-bit nằm trong phạm vi số nguyên an toàn JS.

Repository sử dụng một bộ lọc equality trên Firestore, các điều kiện khác/tổng hợp trong Python. Không dùng SQLAlchemy; không cần composite indexes với cách truy vấn hiện tại. Thao tác ghi và nhật ký thực hiện trong transaction Firestore, các lần đọc được hoàn tất trước khi ghi. Guard dùng để điều phối ghi/kiểm tra duy nhất phù hợp ứng dụng gia đình nhỏ; có thể gây tranh chấp khi có nhiều người ghi đồng thời. Truy vấn lịch sử lớn và tìm nhóm có thể tốn nhiều document reads; cần tối ưu theo tháng, phân trang, composite index và bộ đếm khi mở rộng. CORS không thay thế phân quyền; backend kiểm tra JWT và membership.

## 9. Kiểm thử và giới hạn

Trong backend: `pytest -q` (adapter bộ nhớ test-only, không dùng trong triển khai). Trong frontend: `npm test`. Có thể chạy cùng bộ test với Firebase Emulator: cài Firebase CLI/Java theo hướng dẫn chính thức, ở root chạy `firebase emulators:start --only firestore --project demo-family-money`; ở terminal backend đặt `FIRESTORE_EMULATOR_HOST=127.0.0.1:8080`, rồi `pytest -q`. Test tự tạo project ID demo riêng; không dùng credentials thật. Bỏ biến FIRESTORE_EMULATOR_HOST khi deploy.

Kết quả trong môi trường tạo source: kiểm thử API với memory adapter, kiểm thử JS và build Pages. Firebase Admin SDK chưa được chạy với emulator/dự án thật tại đây, vì môi trường thiếu SDK và không có credentials. Vì vậy cần chạy kiểm thử Firestore thật trước khi sử dụng dữ liệu tài chính thật. Bản mới chưa được triển khai vào tài khoản của bạn. Gói Free Render có thể ngủ khi không có truy cập; Firestore có quota và có thể phát sinh phí khi vượt giới hạn. Kiểm tra billing và backup.

Tài liệu chính thức:
- https://firebase.google.com/docs/admin/setup
- https://firebase.google.com/docs/firestore/manage-data/transactions
- https://firebase.google.com/docs/firestore/security/get-started
- https://render.com/docs/blueprint-spec
- https://render.com/docs/free
- https://developers.cloudflare.com/pages/framework-guides/deploy-anything/
