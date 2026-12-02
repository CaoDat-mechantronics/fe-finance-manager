# Family Money v1.0.8 — Security Update (bản kiểm thử trước production)

Nâng cấp từ ZIP v1.0.7 PWA. Giữ nguyên nghiệp vụ, CSS gốc, mobile navigation, REST API tài chính, cấu trúc Firestore và dữ liệu. Thay luồng cấp JWT bằng phiên có thể thu hồi. Không xóa hoặc chuyển đổi dữ liệu cũ. Không đưa `.env`, `secret.json` hoặc private key lên GitHub.

**Trạng thái bàn giao:** backend 27 test đạt (20 cũ + 7 mới), 1 bài kiểm thử chữ ký WebAuthn thật bị skip do môi trường không tải được `webauthn`. Frontend 20 test đạt (15 cũ + 5 mới). Build Pages thành công với API_URL mẫu. Test backend chạy adapter memory; chưa kiểm thử Firestore thật, dependency đầy đủ trên Render, trình duyệt thực tế hay Face ID/vân tay trên điện thoại. Đây chưa phải bản đã kiểm toán bảo mật; triển khai staging bằng dự án Firebase thử nghiệm trước khi sử dụng dữ liệu thật.

## 1. Cách hoạt động

- Passkey dùng WebAuthn và thư viện Python `webauthn==2.8.0`, xác minh chữ ký, challenge ngẫu nhiên 32 bytes, origin và RP ID, yêu cầu user verification. Challenge dùng một lần, hạn 120 giây. Đăng ký yêu cầu phiên hợp lệ và nhập lại mật khẩu; đăng nhập dùng credential discoverable, đối chiếu userHandle. Không tự nhận diện khuôn mặt hoặc vân tay; điện thoại quyết định dùng khuôn mặt, vân tay hoặc PIN/mã khóa. Passkey có thể đồng bộ giữa các thiết bị qua trình quản lý mật khẩu.
- Ảnh đại diện là chức năng riêng. Chụp qua trình chọn ảnh/camera của hệ điều hành (khả năng mở camera tùy thiết bị), hoặc tải ảnh. Server kiểm tra, mã hóa lại JPEG, tối đa 512px, loại metadata; chỉ chính chủ xem qua API. Không dùng ảnh để xác thực.
- Access token JWT ngắn hạn mặc định 10 phút, giới hạn 1–15 phút kể cả khi cấu hình cũ là 10080; chỉ lưu trong bộ nhớ JS. Refresh token ngẫu nhiên, chỉ lưu SHA-256 tại Firestore, xoay vòng mỗi lần sử dụng; dùng lại token liền trước sẽ thu hồi phiên. Token cũ hơn vẫn bị từ chối. Trình duyệt dùng Web Locks để giảm xung đột khi nhiều tab; trình duyệt không hỗ trợ có thể phải đăng nhập lại khi refresh đồng thời.
- Tùy chọn “Duy trì phiên tối đa 30 ngày” lưu refresh token ở localStorage; nếu không chọn, dùng sessionStorage và thời hạn tối đa 12 giờ. **30 ngày là trần tuyệt đối, không phải thời gian bỏ qua khóa ứng dụng.** Mặc định sau 5 phút không thao tác, giao diện đóng phiên, che dữ liệu, yêu cầu đăng nhập lại bằng Passkey hoặc mật khẩu. Đăng nhập lại tạo phiên mới. Backend kiểm tra idle 6 phút, heartbeat khi có thao tác khoảng 45–60 giây. Không lưu mật khẩu. Khi offline, client xóa phiên ngay; nếu không gửi được lệnh thu hồi, server hết hạn idle. Không hỗ trợ mở khóa offline. Form chưa lưu có thể mất khi tự khóa.
- Refresh token trong localStorage/sessionStorage vẫn có rủi ro nếu trang bị XSS. CSP hạn chế script ngoài và chặn nhúng iframe; không thay thế kiểm toán bảo mật. Với triển khai công khai hoặc yêu cầu bảo mật cao, nên chuyển sang cookie HttpOnly/Secure/SameSite qua proxy cùng origin, thêm rate limit bền vững ở edge và rà soát dependency. Giới hạn yêu cầu hiện có là per-IP trong mỗi tiến trình, không phải rate limiter phân tán. Chỉ bật ghi nhớ trên thiết bị tin cậy.
- Quản lý phiên: Cài đặt > Ảnh đại diện & bảo mật > Thiết bị/phiên đăng nhập. Một “thiết bị” là phiên trình duyệt, không phải ID phần cứng. Thu hồi kiểm tra quyền chủ sở hữu, vô hiệu hóa JWT/refresh của phiên trên server. Thiết bị kia phát hiện khi gọi API tiếp theo; không có push tức thời. Đổi mật khẩu hoặc xóa Passkey thu hồi mọi phiên; Passkey khác vẫn tồn tại, nên xóa Passkey không còn tin cậy nếu mất thiết bị. Không có quy trình khôi phục tài khoản qua email mới; vẫn giữ mật khẩu dự phòng.
- Cập nhật PWA: `version.json` chứa version, notes, revision hash. Build ghi revision giống nhau vào service worker, pwa.js và metadata. Kiểm tra lúc mở, trở lại foreground, online và mỗi 30 phút, hoặc bấm Kiểm tra cập nhật. Hiện ghi chú bản mới và xác nhận trước tải lại; không gửi push khi đóng app. Bản v1.0.7 chỉ có thông báo chung; sau khi lên 1.0.8 mới thấy nội dung bản mới. Mỗi bản sau cập nhật `version.json`, hằng CURRENT_VERSION trong pwa.js, version package.json, label HTML, backend version nếu thay API. Không cache tài chính/API.

## 2. Chuẩn bị và sao lưu

- Giữ bản ZIP v1.0.7 và snapshot/backup Firestore nếu có điều kiện. Dùng Firebase project thử nghiệm cho lần deploy đầu. Không chạy seed.py trên dữ liệu thật. Giữ nguyên ID project Firebase hiện tại khi chuyển chính thức.
- Giữ nguyên tên miền Cloudflare Pages ổn định. Passkey gắn với hostname website (RP ID), không phải hostname Render. Preview URL khác origin không dùng được Passkey production. Chuyển hostname sau khi đăng ký có thể cần đăng ký Passkey lại.
- Cả backend và frontend phải được cập nhật gần nhau (nên thông báo bảo trì). Token v1.0.7 không có session ID nên sẽ bị từ chối: mọi người đăng nhập lại một lần. Frontend cũ không có refresh/heartbeat mới nên không nên dùng lâu với backend mới. Frontend mới không hoạt động đầy đủ với backend cũ. Không rollback auth riêng một bên.

## 3. Render — backend

Nếu repo chỉ có backend, Root Directory để trống; nếu repo chứa cả hai, Root Directory = backend. Cập nhật repo backend bằng các file trong thư mục `backend/` của ZIP đầy đủ, hoặc ZIP backend-only. Không ghi đè `secrets/secret.json` local hay `.env` thật. Commit/push.

Build Command: `pip install -r requirements.txt`
Start Command: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
Health Check Path: `/health`
Python: 3.12.8 (đang dùng trước đây)

Các biến ví dụ (thay bằng hostname thật, không thêm slash cuối):

```dotenv
PYTHON_VERSION=3.12.8
DATABASE_BACKEND=firestore
FIREBASE_PROJECT_ID=YOUR_EXISTING_PROJECT_ID
FIREBASE_SERVICE_ACCOUNT_FILE=/etc/secrets/secret.json
SECRET_KEY=KEEP_EXISTING_RANDOM_SECRET_KEY
CORS_ORIGINS=https://family-money.pages.dev
WEBAUTHN_RP_ID=family-money.pages.dev
WEBAUTHN_ORIGIN=https://family-money.pages.dev
ACCESS_TOKEN_EXPIRE_MINUTES=10
SESSION_IDLE_SECONDS=360
TZ=Asia/Ho_Chi_Minh
```

`SECRET_KEY` giữ giá trị ngẫu nhiên hiện có (không dán placeholder). Nếu dùng Secret Files, giữ secret.json tại `/etc/secrets/secret.json`; nếu dùng `FIREBASE_SERVICE_ACCOUNT_JSON` thì giữ nguyên inline JSON và không cần file. Cấu hình cũ hỗ trợ cả hai, inline ưu tiên. Không đưa key sang Cloudflare.

Ví dụ nếu site là `https://fe-finance-manager.pages.dev`: RP ID = `fe-finance-manager.pages.dev`, ORIGIN = `https://fe-finance-manager.pages.dev`, CORS_ORIGINS cũng chứa origin đó. Nếu dùng custom domain thì dùng custom domain làm RP ID và origin. Bản này cố ý chỉ cho phép 1 origin Passkey chính xác; không cho phép wildcard, không thêm path, không dùng URL Render cho hai biến này. Hai biến bỏ trống thì đăng nhập mật khẩu vẫn hoạt động, Passkey trả 503. Nếu điền sai hoặc thiếu thư viện khi chạy Firestore, startup sẽ từ chối cấu hình.

Save and deploy. Kiểm tra `https://TEN.onrender.com/` (version 1.0.8), `/health`, `/ready` (firestore). `/ready` không kiểm tra toàn bộ quyền ghi; cần test giao dịch.

## 4. Cloudflare Pages — frontend

Cập nhật repo frontend (ZIP frontend-only có file ngay tại gốc). Repo riêng frontend: Root Directory để trống. Repo chung: Root Directory = frontend.

- Build command: `npm run build`
- Build output directory: `dist`
- Framework preset: None
- Production branch: main (hoặc branch hiện tại)
- Environment Variable `API_URL=https://TEN-BACKEND.onrender.com` (URL thật, không `/api`), `NODE_VERSION=22` tùy chọn.

Không cần biến Firebase hay WebAuthn ở frontend. `build.mjs` sinh config API, CSP chỉ cho phép kết nối đúng backend, và revision cho PWA. Kiểm tra `/version.json`, `/manifest.webmanifest`, `/sw.js` sau build. Nếu đã cài PWA từ 1.0.7, cập nhật hoặc đóng/mở lại và đăng nhập. Nếu không thấy bản mới, mở URL website trong trình duyệt và xác nhận `/version.json` hiển thị 1.0.8.

## 5. Firebase

Giữ nguyên toàn bộ dữ liệu và rules deny client access. Không cần Firebase Authentication. Các collection mới tự xuất hiện khi sử dụng:

| Collection | Mục đích |
|---|---|
| security_sessions | hash refresh, phiên, hạn, thiết bị, trạng thái thu hồi |
| security_passkeys | credential ID, public key, sign counter, chủ sở hữu |
| security_challenges | challenge dùng một lần, hạn 120 giây |
| security_avatars | JPEG riêng tư của chủ tài khoản |

User có thêm `auth_epoch` mặc định 0 nếu document cũ chưa có; không cần migration. Dữ liệu tài chính giữ nguyên tên collection và kiểu ID. Có trường `ttl_at` native timestamp trong sessions/challenges; tùy chọn bật Firestore TTL cho từng collection group `security_sessions` và `security_challenges` để dọn document hết hạn (TTL delete có thể phát sinh phí, không cần thiết cho hiệu lực bảo mật). Không bật TTL trên collection nghiệp vụ. Mỗi API có thêm lượt đọc session; heartbeat có ghi Firestore, cân nhắc hạn mức miễn phí.

## 6. Chạy local

Backend: sao chép `.env.example` thành `.env` nếu chưa có, giữ thông tin Firebase test và secret. Thêm `WEBAUTHN_RP_ID=localhost`, `WEBAUTHN_ORIGIN=http://localhost:5500`, CORS_ORIGINS chứa `http://localhost:5500`. Không dùng IP LAN/http cho passkey; mở http://localhost:5500 (localhost là secure context). Chạy `python -m venv .venv`, cài `pip install -r requirements.txt`, rồi `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload`. Frontend: `python -m http.server 5500 --bind 127.0.0.1`. Không dùng build cloud cho local HTTP. Dùng project Firebase test, không dùng database thật để test.

## 7. Kiểm thử bắt buộc trước production

Trong backend đã cài dependencies: `python -m pytest -q` (bài `test_v108_real_webauthn.py` phải chạy, không skip); frontend: `npm test`; build: `API_URL=https://... npm run build` (PowerShell: `$env:API_URL='https://...'; npm run build`).

1. Kiểm tra đăng nhập mật khẩu với tài khoản test cũ, dữ liệu thu chi, tiết kiệm, vay nợ, mục tiêu, nguồn tiền và nhóm vẫn còn.
2. Trên Android Chrome và iPhone Safari/PWA: Cài đặt > Ảnh đại diện & bảo mật > Thêm Passkey; nhập mật khẩu hiện tại; xác thực hệ điều hành. Đăng xuất, bấm đăng nhập Passkey. Kiểm tra Face ID/vân tay/PIN tùy máy. Không hỗ trợ bắt buộc riêng một loại sinh trắc học.
3. Chụp ảnh, tải ảnh, xóa ảnh; kiểm tra ảnh không lộ cho tài khoản khác. HEIC hoặc định dạng không hỗ trợ có thể phải chọn JPEG/PNG.
4. Bật Duy trì phiên, đóng/mở trước 5 phút; kiểm tra refresh token. Để yên 5 phút; xác nhận khóa và đăng nhập lại bằng Passkey. Tắt mạng khi khóa; đảm bảo không hiển thị dữ liệu. Không kỳ vọng giữ bản nháp chưa lưu.
5. Đăng nhập thiết bị B, thu hồi từ A; B phải bị từ chối khi gọi API tiếp theo. Xóa Passkey (mọi phiên bị thu hồi), đăng nhập lại bằng mật khẩu; kiểm tra Passkey đã xóa không thể login.
6. Deploy bản thử nghiệm với version/notes khác; kiểm tra báo cập nhật khi đang mở. Kiểm tra dữ liệu và phiên sau tải lại nếu còn hiệu lực.
7. Kiểm tra security headers (CSP), lỗi CORS, logs, quyền IAM và mức sử dụng Firestore. Kiểm tra `test_v108_real_webauthn.py` không skip. Chỉ chuyển production sau khi hoàn thành.

Tài liệu tham chiếu: https://duo-labs.github.io/py_webauthn/registration.html ; https://duo-labs.github.io/py_webauthn/authentication.html ; https://pypi.org/project/webauthn/2.8.0/ ; https://developer.mozilla.org/en-US/docs/Web/API/PublicKeyCredential .
