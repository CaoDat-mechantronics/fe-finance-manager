> Tài liệu lịch sử v1.0.7. Với v1.0.8, xem SECURITY_GUIDE.md. Cần cập nhật cả backend và frontend.

# Family Money v1.0.7 — PWA (frontend)

Bản này nâng cấp frontend của v1.0.6 Firebase Local Secrets. Backend API vẫn báo phiên bản 1.0.6 vì giữ nguyên toàn bộ backend, Firestore rules, firebase.json và render.yaml. Không cần migrate database. Gói không chứa private key thật.

## Deploy frontend lên Cloudflare Pages

Nếu repo `fe-finance-manager` chỉ chứa frontend, sao chép **nội dung** thư mục `frontend/` trong gói vào thư mục gốc của repo, gồm cả `_headers`, `.nojekyll`, `manifest.webmanifest`, `sw.js`, `offline.html`, `build.mjs`, `assets/`, `index.html`, `package.json` và `tests/`. Không copy `dist/` hay backend vào repo frontend. Nếu repo chứa cả backend và frontend, thay nội dung thư mục `frontend/` tương ứng. Giữ nguyên cấu hình Cloudflare Pages:

| Trường | Giá trị |
| --- | --- |
| Production branch | main (hoặc nhánh đang deploy) |
| Framework preset | None |
| Root directory | để trống nếu repo chỉ chứa frontend; `frontend` nếu monorepo |
| Build command | `npm run build` |
| Build output directory | `dist` |
| API_URL | URL HTTPS Render hiện tại, không kèm `/api` |
| NODE_VERSION | 22 (tùy chọn) |

Push lên GitHub rồi kiểm tra deployment Production. Nếu auto deploy đã bật, Cloudflare tự build; nếu không, chạy lại deployment. Không đổi tên miền Pages, CORS, biến Render hoặc Firebase nếu không cần thiết. PWA không được cấu hình cho Workers riêng, sử dụng Pages hiện tại.

Kiểm tra `https://TEN-MIEN.pages.dev/manifest.webmanifest`, `/sw.js`, `/assets/icons/icon-512.png`, `/assets/js/config.js` (API_URL phải trỏ tới Render thật). Dùng HTTPS (localhost được hỗ trợ để kiểm thử). `build.mjs` tạo hash nội dung phiên bản cho mỗi build, kể cả khi API_URL đổi. Các file cập nhật mới được sao chép vào dist. Không đưa secret.json lên frontend.

## Chạy local Windows

Nếu đã có backend local chạy Firestore, giữ nguyên `.env`, `secrets/secret.json` và môi trường hiện có. Không ghi đè bằng mẫu. Nếu chưa chạy, xem README.md (hướng dẫn backend v1.0.6). Tại frontend chạy `python -m http.server 5500 --bind 127.0.0.1`, mở http://127.0.0.1:5500. Config mặc định gọi http://127.0.0.1:8000. Nếu kiểm tra bằng điện thoại thật, nên dùng website HTTPS đã deploy; HTTP địa chỉ LAN không phải secure context thông thường và không bảo đảm Service Worker hoạt động.

## Cài đặt

- Android: Chrome → mở website → nút Cài đặt ứng dụng trên trang đăng nhập hoặc Cài đặt, hoặc menu trình duyệt → Cài đặt ứng dụng / Thêm vào màn hình chính. Tùy trình duyệt, nút có thể hiển thị hướng dẫn thủ công.
- iPhone: Safari → Chia sẻ → Thêm vào màn hình chính → bật Mở dưới dạng ứng dụng web nếu có → Thêm. Không cần App Store. Nếu từng tạo lối tắt cũ, có thể xóa lối tắt và cài lại để nhận icon và manifest mới.
- Khi mở icon ở chế độ standalone, không có thanh địa chỉ thông thường; thanh trạng thái hệ điều hành vẫn có thể xuất hiện.

## Giao diện và an toàn dữ liệu

Mobile ≤820px: thanh nav cố định, nút + mở form thu chi hiện có trong phạm vi đang chọn, bottom sheet, safe area, lịch rút gọn nhưng chạm ngày sẽ có số chính xác, hiển thị số tiền trong danh sách giao dịch, giao diện sáng/tối và reduced motion. Desktop giữ sidebar và bố cục cũ; bổ sung cài đặt PWA và tăng tương phản dark mode. Logo là biểu tượng nhà + ví tiền, các PNG 192/512/maskable/180 được đóng gói.

Service Worker chỉ cache trang offline tĩnh, không cache API hoặc tài khoản; API yêu cầu cache no-store. Không có hàng đợi ghi offline. Nếu mạng mất sau khi gửi yêu cầu, không tự gửi lại: kiểm tra dữ liệu trước khi thử lại để tránh trùng. Thông báo offline sử dụng trạng thái trình duyệt; lỗi API có thông báo riêng. Dữ liệu đang hiển thị không tự biến thành dữ liệu cập nhật khi mất mạng. Không tự xóa JWT khi lỗi mạng lúc khởi động; lỗi 401 vẫn đăng xuất.

Ứng dụng tự kiểm tra cập nhật khi khởi động, quay lại foreground, có mạng trở lại và mỗi 30 phút khi đang mở. Bản mới được phát hiện và cài đặt chờ; người dùng xác nhận cập nhật để tránh mất biểu mẫu; nếu tất cả cửa sổ cũ đóng, vòng đời Service Worker có thể tự kích hoạt bản mới. Khi mở lại website online, tài nguyên được tải qua mạng (không cache app shell). Không tự tải lại khi đang nhập dữ liệu. Các tab khác có thể cần tải lại để dùng giao diện mới.

## Kiểm thử

- `cd frontend` → `npm test`: 15 bài (11 cũ + 4 PWA), đều đạt trong môi trường bàn giao.
- Build: `API_URL=https://example.onrender.com npm run build` trên Linux, hoặc PowerShell `$env:API_URL='https://example.onrender.com'; npm run build`. URL minh họa không phải backend thực. Build chạy thành công và revision ổn định giữa hai build giống nhau.
- Backend: 20 bài pytest đạt với adapter memory test, không kết nối Firestore thật. Mọi file backend giống byte-for-byte với bản gốc.
- Trình duyệt Chromium bị chính sách môi trường chặn localhost (`ERR_BLOCKED_BY_ADMINISTRATOR`); chưa hoàn tất E2E, chưa kiểm tra trực quan trên thiết bị thật hay deploy lên tài khoản người dùng.
- Sau deploy: thử đăng nhập, thêm/sửa/xóa giao dịch, chọn nhóm, đổi theme, chọn ngày, nút + từ từng tab, kiểm tra safe area, đóng/mở ứng dụng đã cài, tắt mạng, bật lại, và cập nhật khi deploy bản mới. Sử dụng tài khoản test trước khi nhập dữ liệu thật.
