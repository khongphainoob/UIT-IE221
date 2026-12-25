// IE221 presentation deck, following the structure of template/Slide.pptx
// usage: node deck.js <out.pptx>
const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const React = require("react");
const ReactDOMServer = require("react-dom/server");
const sharp = require("sharp");
const fa = require("react-icons/fa");
const { applyTheme } = require(path.join(
  "C:/Users/Windows/.claude/skills/synced/a43e091a-3aa1-48eb-975f-75ef318fcb2b_2bff2742-3f22-426d-805a-d69e19619241/pptx",
  "scripts/apply_theme.js"));

const OUT = process.argv[2] || "deck.pptx";
const ROOT = "D:/UIT/FOUNDATIONAL SUBJECTS/IE221-Kỹ Thuât lập trình python/ĐỒ ÁN/bao_cao";
const DIAG = (f) => path.join(ROOT, "diagrams", f);

const THEME = {
  name: "IE221 Student Finance",
  headFontFace: "Cambria",
  bodyFontFace: "Calibri",
  colors: {
    dk1: "1C2B2D", lt1: "FFFFFF", dk2: "0E4744", lt2: "EDF4F2",
    accent1: "13756F", accent2: "E3A13B", accent3: "C2462E",
    accent4: "5E7D8A", accent5: "9CC5B6", accent6: "2E3E44",
    hlink: "13756F", folHlink: "5E7D8A",
  },
};
const HEX = THEME.colors;

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 x 7.5, same as the template
pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
pres.title = "Hệ thống backend RESTful API quản lý và phân tích chi tiêu sinh viên";
pres.author = "Nhóm IE221";
const C = pres.SchemeColor;

const W = 13.333, M = 0.6, RIGHT = W - M;

// ---------------------------------------------------------------- layouts
pres.defineSlideMaster({
  title: "DARK",
  background: { color: C.text2 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M + 0.2, y: 2.0, w: 8.9, h: 2.2,
      fontFace: "Cambria", fontSize: 38, bold: true, color: C.background1, valign: "top", align: "left", margin: 0 }, text: "" } },
  ],
});
pres.defineSlideMaster({ title: "DARK_BLANK", background: { color: C.text2 }, objects: [] });
pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: C.background1 },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: W - 2 * M, h: 0.85,
      fontFace: "Cambria", fontSize: 32, bold: true, color: C.text2, valign: "middle", align: "left", margin: 0 }, text: "" } },
    { text: { text: "Nhóm 5 · IE221 Kỹ thuật lập trình Python",
      options: { x: M, y: 7.0, w: 6, h: 0.3, fontSize: 10, color: C.accent4, margin: 0 } } },
  ],
  slideNumber: { x: RIGHT - 0.6, y: 7.0, w: 0.6, h: 0.3, fontSize: 10, color: HEX.accent4, align: "right" },
});

// ---------------------------------------------------------------- helpers
const iconCache = {};
async function icon(name, hex) {
  const key = name + hex;
  if (!iconCache[key]) {
    const svg = ReactDOMServer.renderToStaticMarkup(React.createElement(fa[name], { color: "#" + hex, size: 256 }));
    const buf = await sharp(Buffer.from(svg)).resize(256, 256).png().toBuffer();
    iconCache[key] = "image/png;base64," + buf.toString("base64");
  }
  return iconCache[key];
}
const shadow = () => ({ type: "outer", color: "1C2B2D", blur: 8, offset: 2, angle: 90, opacity: 0.12 });

function card(slide, x, y, w, h, name, fill = C.background1, withShadow = true) {
  slide.addShape(pres.shapes.ROUNDED_RECTANGLE, {
    x, y, w, h, rectRadius: 0.08, fill: { color: fill },
    line: { color: HEX.lt2, width: 0.75 }, shadow: withShadow ? shadow() : undefined, objectName: name,
  });
}
async function iconCircle(slide, x, y, d, iconName, fill = C.accent1, iconHex = "FFFFFF", name = "icon") {
  slide.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { type: "none" }, objectName: name + " circle" });
  const s = d * 0.52;
  slide.addImage({ data: await icon(iconName, iconHex), x: x + (d - s) / 2, y: y + (d - s) / 2, w: s, h: s,
    altText: name, objectName: name });
}
// image inside a framed card, keeping aspect ratio; returns card width
function pngRatio(file) {
  const b = fs.readFileSync(DIAG(file));
  return b.readUInt32BE(16) / b.readUInt32BE(20);
}
function framedImage(slide, file, x, y, maxW, maxH, name, alt) {
  const pad = 0.12, ratio = pngRatio(file);
  const ih = Math.min(maxH - 2 * pad, (maxW - 2 * pad) / ratio), iw = ih * ratio;
  card(slide, x, y, iw + 2 * pad, ih + 2 * pad, name + " frame", C.background1);
  slide.addImage({ path: DIAG(file), x: x + pad, y: y + pad, w: iw, h: ih, altText: alt, objectName: name });
  return { w: iw + 2 * pad, h: ih + 2 * pad };
}
async function iconRow(slide, x, y, w, iconName, head, body, name) {
  await iconCircle(slide, x, y + 0.05, 0.62, iconName, C.accent1, "FFFFFF", name + " icon");
  slide.addText([
    { text: head, options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
    { text: body, options: { fontSize: 15, color: C.text1 } },
  ], { x: x + 0.85, y, w: w - 0.85, h: 1.3, valign: "top", margin: 0, paraSpaceAfter: 4, isTextBox: true, objectName: name });
}
function title(slide, t) { slide.addText(t, { placeholder: "title" }); }

// ---------------------------------------------------------------- slides
async function build() {
  // 1. Cover -----------------------------------------------------------------
  pres.addSection({ title: "Mở đầu" });
  let s = pres.addSlide({ masterName: "DARK", sectionTitle: "Mở đầu" });
  s.addText("ĐẠI HỌC QUỐC GIA TP. HỒ CHÍ MINH · TRƯỜNG ĐẠI HỌC CÔNG NGHỆ THÔNG TIN", {
    x: M + 0.2, y: 0.6, w: 11, h: 0.4, fontSize: 14, bold: true, color: C.accent5, charSpacing: 1, margin: 0, isTextBox: true });
  s.addText("ĐỒ ÁN MÔN HỌC IE221 · KỸ THUẬT LẬP TRÌNH PYTHON", {
    x: M + 0.2, y: 1.05, w: 11, h: 0.4, fontSize: 14, color: C.accent2, charSpacing: 1, margin: 0, isTextBox: true });
  title(s, "Hệ thống backend RESTful API quản lý và phân tích chi tiêu sinh viên");
  s.addText([
    { text: "Nhóm 5", options: { bold: true, fontSize: 18, color: C.accent2, breakLine: true } },
    { text: "Trương Huy Hoàng · 24520574", options: { fontSize: 16, color: C.background1, breakLine: true } },
    { text: "Phạm Nguyễn Nhật Huy · 24520691", options: { fontSize: 16, color: C.background1, breakLine: true } },
    { text: "Lê Huy Hoàng · 24520541", options: { fontSize: 16, color: C.background1 } },
  ], { x: M + 0.2, y: 4.75, w: 5, h: 1.5, margin: 0, paraSpaceAfter: 2, valign: "top", isTextBox: true, objectName: "group" });
  s.addText("TP. Hồ Chí Minh, 12/2026", { x: M + 0.2, y: 6.6, w: 5, h: 0.3, fontSize: 12, color: C.accent5, margin: 0, isTextBox: true });
  await iconCircle(s, 9.75, 1.85, 2.7, "FaWallet", C.accent2, HEX.dk2, "cover wallet");
  s.addText("Django · DRF · PostgreSQL · Pandas · scikit-learn", {
    x: 8.6, y: 4.85, w: 5.0, h: 0.4, fontSize: 13, color: C.accent5, align: "center", margin: 0, isTextBox: true });
  s.addNotes("Chào thầy và các bạn. Nhóm em trình bày đồ án: hệ thống backend RESTful API quản lý và phân tích chi tiêu cho sinh viên, xây dựng bằng Django và Django REST Framework.");

  // 2. Agenda -----------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Mở đầu" });
  title(s, "Nội dung");
  const agenda = [
    ["01", "Giới thiệu", "Bài toán và hướng giải quyết"],
    ["02", "Cơ sở dữ liệu", "7 bảng, ràng buộc toàn vẹn"],
    ["03", "Chức năng và kiểm thử", "22 chức năng, 4 bài toán phân tích, 212 ca kiểm thử"],
    ["04", "Thiết kế hệ thống", "Kiến trúc phân tầng, sơ đồ lớp, luồng ghi khoản chi"],
    ["05", "Kiến trúc triển khai", "Docker Compose, mô hình học máy huấn luyện riêng"],
    ["06", "Kết luận", "Kết quả đạt được và hạn chế"],
  ];
  const aw = 3.8, ah = 2.35, gap = (W - 2 * M - 3 * aw) / 2;
  agenda.forEach(([n, h, d], i) => {
    const x = M + (i % 3) * (aw + gap), y = 1.55 + Math.floor(i / 3) * (ah + 0.35);
    card(s, x, y, aw, ah, "agenda " + n, i === 3 ? C.background2 : C.background1);
    s.addText([
      { text: n, options: { fontFace: "Cambria", fontSize: 30, bold: true, color: C.accent2, breakLine: true } },
      { text: h, options: { fontSize: 20, bold: true, color: C.text2, breakLine: true } },
      { text: d, options: { fontSize: 14, color: C.accent4 } },
    ], { x: x + 0.3, y: y + 0.25, w: aw - 0.6, h: ah - 0.5, valign: "top", margin: 0, paraSpaceAfter: 4, isTextBox: true, objectName: "agenda text " + n });
  });
  s.addNotes("Bài trình bày gồm sáu phần, đi theo đúng sáu mục của báo cáo. Phần thiết kế hệ thống là phần chính. Sau đó nhóm sẽ demo khoảng 8 phút.");

  // 3. Introduction -------------------------------------------------------------
  pres.addSection({ title: "Nội dung" });
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Nội dung" });
  title(s, "1. Giới thiệu");
  const intro = [
    ["Bài toán", "Sinh viên thường chỉ biết mình hết tiền khi ví đã cạn. Hệ thống ghi lại thu chi, theo dõi ngân sách tháng, dự báo ngày cạn ví và cảnh báo khoản chi bất thường."],
    ["Giải pháp", "Backend RESTful API bằng Django và Django REST Framework, mô hình MVT mở rộng thêm tầng Service, Repository và Engine phân tích; dữ liệu trên PostgreSQL 16."],
    ["Nguồn gốc", "Nhóm tự phân tích, thiết kế và viết mã, không dựa trên đề tài mẫu. Mô hình RandomForest được huấn luyện trên dữ liệu công khai Berka."],
  ];
  s.addText(intro.flatMap(([h, b], i) => [
    { text: h, options: { bold: true, fontSize: 18, color: C.accent1, breakLine: true } },
    { text: b, options: { fontSize: 16, color: C.text1, breakLine: i < intro.length - 1, paraSpaceAfter: 14 } },
  ]), { x: M, y: 1.55, w: 6.3, h: 4.9, valign: "top", margin: 0, paraSpaceAfter: 4, isTextBox: true, objectName: "intro text" });
  const stats = [["7", "bảng dữ liệu"], ["22", "chức năng"], ["41", "thao tác API"], ["212", "ca kiểm thử đều đạt"]];
  const sx = 7.25, sw = 2.6, sg = RIGHT - sx - 2 * sw, sh = 2.3;
  stats.forEach(([n, l], i) => {
    const x = sx + (i % 2) * (sw + sg), y = 1.55 + Math.floor(i / 2) * (sh + 0.3);
    card(s, x, y, sw, sh, "stat " + l, C.background2, false);
    s.addText([
      { text: n, options: { fontFace: "Cambria", fontSize: 54, bold: true, color: C.accent1, breakLine: true } },
      { text: l, options: { fontSize: 15, color: C.text1 } },
    ], { x: x + 0.25, y: y + 0.2, w: sw - 0.5, h: sh - 0.4, valign: "middle", margin: 0, isTextBox: true, objectName: "stat text " + l });
  });
  s.addNotes("Bài toán: sinh viên khó tự theo dõi chi tiêu và thường chỉ nhận ra khi đã hết tiền. Nhóm xây dựng backend API để ghi nhận thu chi, quản lý ngân sách, dự báo ngày cạn ví và phát hiện chi tiêu bất thường. Toàn bộ do nhóm tự thiết kế. Kết quả: 7 bảng, 22 chức năng, 41 thao tác API và 212 ca kiểm thử đều đạt.");

  // 4. Database ----------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Nội dung" });
  title(s, "2. Cơ sở dữ liệu");
  framedImage(s, "hinh1_erd.png", M, 1.4, 6.0, 5.45, "ERD", "Lược đồ cơ sở dữ liệu 7 bảng");
  const rx = 6.95, rw = RIGHT - rx;
  await iconRow(s, rx, 1.55, rw, "FaKey", "Khóa UUID và xóa mềm",
    "Mọi bảng kế thừa BaseModel: khóa UUID, thời điểm tạo, cập nhật và cờ is_deleted. Giao dịch đã xóa vẫn còn để đối soát.", "db row 1");
  await iconRow(s, rx, 3.05, rw, "FaShieldAlt", "Ràng buộc ngay trong CSDL",
    "CHECK chặn số dư âm, số tiền bằng 0, tháng ngoài 1–12; UNIQUE bảo đảm mỗi danh mục chỉ có một hạn mức mỗi tháng.", "db row 2");
  await iconRow(s, rx, 4.55, rw, "FaLayerGroup", "Chuẩn hóa: 4 bảng đạt 3NF",
    "Giao dịch, hóa đơn, cảnh báo giữ user_id có chủ đích (2NF) để lọc theo chủ sở hữu; đối chiếu dữ liệu mẫu: 0 bản ghi lệch.", "db row 3");
  s.addText("Dữ liệu mẫu: 1.025 giao dịch của 6 sinh viên trong 60 ngày, có 18 khoản bất thường gài nhãn sẵn.", {
    x: rx, y: 6.1, w: rw, h: 0.6, fontSize: 14, italic: true, color: C.accent4, margin: 0, valign: "top", isTextBox: true });
  s.addNotes("Cơ sở dữ liệu gồm 7 bảng, bảng người dùng là trung tâm. Ba điểm chính: thứ nhất, khóa UUID và xóa mềm để giữ lịch sử đối soát. Thứ hai, ràng buộc CHECK và UNIQUE đặt ngay trong cơ sở dữ liệu, nên dù tầng ứng dụng có lỗi thì dữ liệu sai vẫn bị chặn. Thứ ba, về chuẩn hóa: tất cả các bảng đạt 1NF và 2NF vì khóa chính là một cột UUID; bốn bảng tài khoản, ví, danh mục, hạn mức đạt 3NF. Ba bảng giao dịch, hóa đơn và cảnh báo giữ cột user_id dù suy ra được qua ví, nên chỉ đạt 2NF theo định nghĩa chặt; nhóm giữ có chủ đích để mọi truy vấn lọc theo chủ sở hữu bằng một điều kiện có chỉ mục, và khi ví hoặc hạn mức bị xóa thì vẫn biết bản ghi thuộc về ai.");

  // 5. Functions ----------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Nội dung" });
  title(s, "3.1 Sơ đồ chức năng");
  const fw = framedImage(s, "hinh2_chuc_nang.png", M, 1.4, 8.4, 4.75, "FDD", "Sơ đồ chức năng 5 phân hệ").w;
  const ux = M + fw + 0.35, uw = RIGHT - ux;
  card(s, ux, 1.4, uw, 2.2, "student card", C.background2, false);
  await iconCircle(s, ux + 0.25, 1.6, 0.6, "FaUserGraduate", C.accent1, "FFFFFF", "student icon");
  s.addText([
    { text: "Sinh viên", options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
    { text: "Toàn bộ chức năng quản lý và phân tích trên dữ liệu của chính mình", options: { fontSize: 15, color: C.text1 } },
  ], { x: ux + 0.25, y: 2.3, w: uw - 0.5, h: 1.2, margin: 0, valign: "top", isTextBox: true, objectName: "student text" });
  card(s, ux, 3.95, uw, 2.2, "admin card", C.background2, false);
  await iconCircle(s, ux + 0.25, 4.15, 0.6, "FaUserShield", C.accent4, "FFFFFF", "admin icon");
  s.addText([
    { text: "Quản trị viên", options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
    { text: "Xem thống kê, khóa và mở tài khoản sinh viên", options: { fontSize: 15, color: C.text1 } },
  ], { x: ux + 0.25, y: 4.85, w: uw - 0.5, h: 1.2, margin: 0, valign: "top", isTextBox: true, objectName: "admin text" });
  s.addText("22 chức năng chia thành 5 phân hệ · 41 thao tác API có tài liệu trên Swagger UI", {
    x: M, y: 6.35, w: W - 2 * M, h: 0.4, fontSize: 15, italic: true, color: C.accent4, margin: 0, isTextBox: true });
  s.addNotes("Hệ thống có hai loại người dùng. Sinh viên dùng toàn bộ chức năng trên dữ liệu của mình, quản trị viên xem thống kê và khóa tài khoản. 22 chức năng chia thành 5 phân hệ: xác thực, ví và danh mục, giao dịch và hóa đơn định kỳ, ngân sách và cảnh báo, phân tích và dự báo.");

  // 9. Algorithms ------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Nội dung" });
  title(s, "3.2 Các bài toán phân tích");
  const algos = [
    ["FaChartLine", "Dự báo ngày cạn ví", "HuberRegressor trên chi tiêu theo ngày",
      "Số ngày còn trụ = số dư khả dụng ÷ tốc độ chi. Một ngày mua laptop không kéo lệch cả xu hướng."],
    ["FaSearchDollar", "Phát hiện chi bất thường", "Modified Z ≥ 3,5 và vượt Q3 + 1,5·IQR và ≥ 100.000 đ",
      "So trong cùng danh mục; trung vị và MAD không bị chính khoản bất thường kéo lệch."],
    ["FaHeartbeat", "Điểm sức khỏe tài chính", "Tổng có trọng số 30 / 30 / 20 / 10 / 10",
      "≥ 75 SAFE · 50–74 WARNING · < 50 HIGH_RISK; API trả điểm từng thành phần để tính lại được."],
    ["FaTree", "Tín hiệu rủi ro bằng học máy", "RandomForest trên dữ liệu Berka",
      "682 khoản vay, 9 đặc trưng tỷ lệ; cùng một hàm tính đặc trưng khi huấn luyện và khi phục vụ."],
  ];
  const gw = (W - 2 * M - 0.35) / 2, gh = 2.55;
  for (let i = 0; i < algos.length; i++) {
    const [ic, h, m, b] = algos[i];
    const x = M + (i % 2) * (gw + 0.35), y = 1.45 + Math.floor(i / 2) * (gh + 0.3);
    card(s, x, y, gw, gh, "algo " + h, C.background1);
    await iconCircle(s, x + 0.3, y + 0.3, 0.7, ic, C.accent1, "FFFFFF", "algo icon " + h);
    s.addText([
      { text: h, options: { bold: true, fontSize: 19, color: C.text2, breakLine: true } },
      { text: m, options: { bold: true, fontSize: 15, color: C.accent1, breakLine: true } },
      { text: b, options: { fontSize: 15, color: C.text1 } },
    ], { x: x + 1.25, y: y + 0.25, w: gw - 1.5, h: gh - 0.45, valign: "top", margin: 0, paraSpaceAfter: 6, isTextBox: true, objectName: "algo text " + h });
  }
  s.addNotes("Nhóm chọn các phương pháp giải thích được và tính tay được. Dự báo ngày cạn ví dùng hồi quy Huber để không bị một ngày chi đột biến kéo lệch. Phát hiện bất thường yêu cầu đồng thời ba điều kiện. Điểm sức khỏe là tổng có trọng số của năm thành phần. Riêng mô hình RandomForest được huấn luyện trên dữ liệu ngân hàng Berka, chỉ dùng làm tín hiệu tham khảo.");

  // 10. Testing & evaluation ---------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Nội dung" });
  title(s, "3.3 Kiểm thử và đánh giá");
  const tw = 6.3;
  card(s, M, 1.4, tw, 5.4, "tests card", C.background1);
  s.addText([
    { text: "212 / 212", options: { fontFace: "Cambria", fontSize: 48, bold: true, color: C.accent1, breakLine: true } },
    { text: "ca kiểm thử pytest đều đạt · OpenAPI hợp lệ, 0 cảnh báo", options: { fontSize: 15, color: C.text1 } },
  ], { x: M + 0.3, y: 1.55, w: tw - 0.6, h: 1.3, margin: 0, valign: "top", isTextBox: true, objectName: "tests headline" });
  s.addChart(pres.charts.BAR, [{
    name: "Số ca kiểm thử",
    labels: ["Hợp đồng OpenAPI", "Ràng buộc, lớp lõi, seed", "Xác thực, phân quyền", "API, service phân tích", "Ví, giao dịch, ngân sách", "Engine Python thuần"],
    values: [2, 23, 23, 36, 43, 85],
  }], {
    x: M + 0.15, y: 2.95, w: tw - 0.3, h: 3.7, barDir: "bar", chartColors: [HEX.accent1],
    showValue: true, dataLabelPosition: "outEnd", dataLabelColor: HEX.dk1, dataLabelFontSize: 12, dataLabelFontFace: "+mn-lt",
    catAxisLabelColor: HEX.dk1, catAxisLabelFontSize: 12, catAxisLabelFontFace: "+mn-lt",
    valAxisHidden: true, valGridLine: { style: "none" }, catGridLine: { style: "none" },
    showLegend: false, showTitle: false, barGapWidthPct: 45, objectName: "tests by group",
  });
  const evals = [
    ["0,95", "F1 phát hiện bất thường", "Bắt đủ 18/18 khoản gài nhãn, có 2 cảnh báo nhầm"],
    ["4 / 6", "Huber có MAE thấp nhất", "ở 4/6 sinh viên; trung bình 282.184 so với 291.895 đ/ngày"],
    ["0,807", "ROC-AUC của RandomForest", "Logistic Regression 0,741 · luật một ngưỡng 0,672"],
  ];
  const ex = M + tw + 0.35, ew = RIGHT - ex, eh = 1.6;
  evals.forEach(([n, l, d], i) => {
    const y = 1.4 + i * (eh + 0.3);
    card(s, ex, y, ew, eh, "eval " + l, C.background2, false);
    s.addText(n, { x: ex + 0.2, y: y + 0.2, w: 1.9, h: eh - 0.4, fontFace: "Cambria", fontSize: 36, bold: true,
      color: C.accent1, valign: "middle", margin: 0, isTextBox: true, objectName: "eval num " + i });
    s.addText([
      { text: l, options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
      { text: d, options: { fontSize: 14, color: C.text1 } },
    ], { x: ex + 2.2, y: y + 0.15, w: ew - 2.4, h: eh - 0.3, valign: "middle", margin: 0, isTextBox: true, objectName: "eval text " + i });
  });
  s.addNotes("Về tính đúng đắn: 212 ca kiểm thử tự động đều đạt, nhiều nhất ở tầng engine. Tài liệu OpenAPI kiểm tra hợp lệ, không cảnh báo. Đánh giá định lượng: bộ phát hiện bất thường bắt đủ 18 khoản gài nhãn, F1 0,95. Huber có sai số thấp nhất ở 4 trên 6 sinh viên, tuy chênh lệch với EWM rất nhỏ. RandomForest đạt ROC-AUC 0,807, cao hơn hai phương pháp đối chứng. Lưu ý dữ liệu đánh giá phần lớn do nhóm mô phỏng.");

  // Design section -------------------------------------------------------------
  pres.addSection({ title: "Thiết kế" });
  // 6. Layered architecture ---------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Thiết kế" });
  title(s, "4.1 Kiến trúc phân tầng");
  const af = framedImage(s, "hinh3_kien_truc.png", M, 1.4, 7.4, 5.45, "architecture", "Kiến trúc MVT mở rộng");
  const layers = [
    ["View + Serializer", "Kiểm tra quyền (IsAdmin, IsStudentOwner), kiểm tra dữ liệu vào, trả JSON"],
    ["Service", "Chứa nghiệp vụ và quyết định phạm vi transaction.atomic"],
    ["Repository", "Gom truy vấn ORM: select_related, select_for_update, aggregate"],
    ["Engine", "Python thuần, không import Django, kiểm thử được mà không cần CSDL"],
  ];
  const lx = M + 7.4 + 0.35, lw = RIGHT - lx;
  layers.forEach(([h, b], i) => {
    const y = 1.4 + i * 1.3;
    card(s, lx, y, lw, 1.15, "layer " + h, i === 3 ? C.background2 : C.background1, false);
    s.addText(String(i + 1), { x: lx + 0.2, y: y + 0.3, w: 0.56, h: 0.56, shape: pres.shapes.OVAL, fill: { color: C.accent2 },
      fontSize: 16, bold: true, color: C.text2, align: "center", valign: "middle", margin: 0, objectName: "layer num " + (i + 1) });
    s.addText([
      { text: h, options: { bold: true, fontSize: 17, color: C.text2, breakLine: true } },
      { text: b, options: { fontSize: 14, color: C.text1 } },
    ], { x: lx + 0.95, y: y + 0.06, w: lw - 1.1, h: 1.03, valign: "middle", margin: 0, isTextBox: true, objectName: "layer text " + h });
  });
  s.addText("Ngoại lệ: API hồ sơ, quản trị, danh mục và thông tin hóa đơn xử lý ngay trong View. Mọi thao tác đổi số dư ví đều qua Service.", {
    x: M, y: 1.4 + af.h + 0.25, w: 7.4, h: 0.6, fontSize: 14, italic: true, color: C.accent4, margin: 0, valign: "top", isTextBox: true });
  s.addNotes("Nhóm giữ mô hình MVT của Django nhưng tách thêm tầng. View chỉ kiểm tra quyền và dữ liệu vào. Service chứa nghiệp vụ và quyết định phạm vi giao dịch. Repository gom truy vấn ORM. Engine là Python thuần, không import Django, nên kiểm thử độc lập được. Nhóm cũng nói rõ ngoại lệ: các API hồ sơ, quản trị, danh mục và thông tin hóa đơn xử lý ngay trong View vì chỉ đọc hoặc sửa một bảng; còn mọi thao tác đổi số dư ví đều đi qua Service.");

  // 7. Class diagram ----------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Thiết kế" });
  title(s, "4.2 Sơ đồ lớp và mẫu thiết kế");
  const cf = framedImage(s, "hinh5_so_do_lop_phan_tich.png", M, 1.4, 7.4, 5.45, "class diagram", "Sơ đồ lớp tầng phân tích");
  const patterns = [
    ["FaProjectDiagram", "Template Method", "analyze() là @final: validate → preprocess → has_enough_data → compute. Bốn lớp con chỉ cài các bước."],
    ["FaRandom", "Strategy", "Chọn chiến lược tiết kiệm theo mức rủi ro; xuất báo cáo CSV hoặc Excel qua BaseReportExporter."],
    ["FaCubes", "Singleton + Protocol", "MLModelRegistry nạp mô hình một lần; MLRiskClassifier chỉ phụ thuộc giao diện ModelProvider."],
  ];
  for (let i = 0; i < patterns.length; i++) {
    const [ic, h, b] = patterns[i];
    const y = 1.4 + i * 1.82, lx = M + cf.w + 0.35, lw = RIGHT - lx;
    card(s, lx, y, lw, 1.6, "pattern " + h, C.background1);
    await iconCircle(s, lx + 0.25, y + 0.25, 0.6, ic, C.accent1, "FFFFFF", "pattern icon " + h);
    s.addText([
      { text: h, options: { bold: true, fontSize: 18, color: C.text2, breakLine: true } },
      { text: b, options: { fontSize: 14, color: C.text1 } },
    ], { x: lx + 1.05, y: y + 0.15, w: lw - 1.25, h: 1.3, valign: "top", margin: 0, isTextBox: true, objectName: "pattern text " + h });
  }
  s.addNotes("Phần phân tích là nơi áp dụng hướng đối tượng rõ nhất. Template Method: lớp trừu tượng cố định trình tự phân tích, khi thiếu dữ liệu cả bốn lớp con đều trả INSUFFICIENT_DATA theo cùng một cách. Strategy: chọn chiến lược tiết kiệm theo mức rủi ro, và chọn định dạng xuất CSV hay Excel. Singleton cùng Protocol: mô hình học máy chỉ nạp một lần, và có thể thay bằng mô hình giả khi kiểm thử.");

  // 8. Most satisfying feature --------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Thiết kế" });
  title(s, "4.3 Hài lòng nhất: ghi nhận một khoản chi");
  const sw5 = framedImage(s, "hinh6_tuan_tu_giao_dich.png", M, 1.4, 6.4, 5.45, "sequence", "Sơ đồ tuần tự ghi nhận khoản chi").w;
  const qx = M + sw5 + 0.4, qw = RIGHT - qx;
  s.addText([
    { text: "POST /api/v1/transactions/", options: { bold: true, fontSize: 18, color: C.accent1, breakLine: true } },
    { text: "Mọi bước nằm trong một @transaction.atomic: cùng thành công hoặc cùng bị hủy.", options: { fontSize: 16, color: C.text1 } },
  ], { x: qx, y: 1.4, w: qw, h: 0.95, margin: 0, valign: "top", isTextBox: true, objectName: "feature intro" });
  const steps = [
    ["Khóa ví", "SELECT … FOR UPDATE: hai yêu cầu chi cùng lúc không thể cùng thấy đủ tiền."],
    ["Thiếu tiền → 400", "InsufficientBalanceException, hoàn tác toàn bộ, trả mã insufficient_balance."],
    ["Xét bất thường trước khi lưu", "Khoản chi mới không làm lệch trung vị dùng để so sánh."],
    ["Cảnh báo khi vừa vượt ngưỡng", "79% → 81% mới cảnh báo; vượt cả 80% và 100% thì sinh đủ hai cảnh báo."],
  ];
  const kh = 1.02;
  steps.forEach(([h, b], i) => {
    const x = qx, kw = qw, y = 2.45 + i * (kh + 0.12);
    card(s, x, y, kw, kh, "step " + (i + 1), C.background2, false);
    s.addText(String(i + 1), { x: x + 0.2, y: y + 0.26, w: 0.5, h: 0.5, shape: pres.shapes.OVAL, fill: { color: C.accent2 },
      fontSize: 15, bold: true, color: C.text2, align: "center", valign: "middle", margin: 0, objectName: "step num " + (i + 1) });
    s.addText([
      { text: h, options: { bold: true, fontSize: 16, color: C.text2, breakLine: true } },
      { text: b, options: { fontSize: 14, color: C.text1 } },
    ], { x: x + 0.9, y: y + 0.08, w: kw - 1.1, h: kh - 0.16, valign: "middle", margin: 0, isTextBox: true, objectName: "step text " + (i + 1) });
  });
  s.addNotes("Đây là chức năng nhóm hài lòng nhất. Chỉ một yêu cầu POST nhưng hệ thống phải làm bốn việc trong cùng một giao dịch. Một: khóa dòng ví, nên hai yêu cầu chi cùng lúc không thể cùng trừ tiền. Hai: nếu thiếu tiền thì hủy toàn bộ và trả mã 400. Ba: kiểm tra bất thường trước khi lưu để khoản chi mới không làm lệch mốc so sánh. Bốn: chỉ cảnh báo khi vừa vượt ngưỡng, tránh gửi cảnh báo trùng.");

  // 5. Deployment ---------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Thiết kế" });
  title(s, "5. Kiến trúc triển khai");
  const df = framedImage(s, "hinh7_trien_khai.png", M, 1.4, W - 2 * M, 3.7, "deployment", "Kiến trúc triển khai bằng Docker Compose");
  const dy = 1.4 + df.h + 0.3, dw2 = (W - 2 * M - 0.7) / 3, dx = (i) => M + i * (dw2 + 0.35);
  await iconRow(s, dx(0), dy, dw2, "FaDatabase", "Container db",
    "PostgreSQL 16, dữ liệu nằm trong volume; cổng 5432 mở ra máy ở 5433.", "deploy row 1");
  await iconRow(s, dx(1), dy, dw2, "FaServer", "Container web",
    "Chờ pg_isready rồi chạy migrate, seed_data, runserver ở cổng 8000.", "deploy row 2");
  await iconRow(s, dx(2), dy, dw2, "FaBrain", "Mô hình huấn luyện riêng",
    "risk_rf_berka.joblib kèm manifest sha256; web chỉ đọc tệp này.", "deploy row 3");
  s.addText("Không bật Docker thì cấu hình tự chuyển sang SQLite.", {
    x: M, y: dy + 1.35, w: W - 2 * M, h: 0.35, fontSize: 14, italic: true, color: C.accent4, margin: 0, valign: "top", isTextBox: true });
  s.addNotes("Hệ thống đóng gói bằng Docker Compose với hai container. Container db chạy PostgreSQL 16, dữ liệu nằm trong volume nên không mất khi khởi động lại; cổng được mở ra 5433 để không trùng PostgreSQL cài sẵn trên Windows. Container web chỉ khởi động khi db sẵn sàng, rồi chạy migrate, nạp dữ liệu mẫu và chạy server. Mô hình RandomForest được huấn luyện ngoại tuyến bằng script riêng, kèm manifest ghi mã băm; lúc chạy web chỉ đọc tệp mô hình.");

  // 6. Conclusion section --------------------------------------------------------
  pres.addSection({ title: "Kết luận" });
  // 11. Conclusion -------------------------------------------------------------
  s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "Kết luận" });
  title(s, "6. Kết luận");
  const cw = (W - 2 * M - 0.4) / 2;
  const cols = [
    ["FaCheckCircle", C.accent1, "Đạt được", [
      "Backend REST hoàn chỉnh: 7 bảng, 22 chức năng, 41 API có Swagger",
      "MVT mở rộng Service, Repository, Engine; áp dụng ba mẫu thiết kế",
      "Ghi nhận khoản chi an toàn khi chạy đồng thời, tất cả hoặc không",
      "Các thuật toán phân tích đều có số liệu kiểm chứng",
    ]],
    ["FaExclamationTriangle", C.accent3, "Hạn chế", [
      "Dữ liệu đánh giá chủ yếu do nhóm mô phỏng",
      "Giao dịch còn phải nhập tay",
      "RandomForest học từ dữ liệu ngân hàng Séc, chỉ để tham khảo",
      "Dashboard chưa có biểu đồ và chưa yêu cầu đăng nhập",
    ]],
  ];
  for (let i = 0; i < cols.length; i++) {
    const [ic, col, h, items] = cols[i];
    const x = M + i * (cw + 0.4);
    card(s, x, 1.45, cw, 4.6, "conclusion " + h, i === 0 ? C.background2 : C.background1);
    await iconCircle(s, x + 0.35, 1.75, 0.7, ic, col, "FFFFFF", "conclusion icon " + h);
    s.addText(h, { x: x + 1.25, y: 1.75, w: cw - 1.6, h: 0.7, fontSize: 22, bold: true, color: C.text2, valign: "middle", margin: 0, isTextBox: true });
    s.addText(items.map((t, k) => ({ text: t, options: { bullet: true, breakLine: k < items.length - 1 } })), {
      x: x + 0.35, y: 2.75, w: cw - 0.7, h: 3.7, fontSize: 16, color: C.text1, valign: "top", margin: 0,
      paraSpaceAfter: 12, isTextBox: true, objectName: "conclusion list " + h });
  }
  s.addNotes("Tóm lại, nhóm đã hoàn thành backend REST với đủ các chức năng đề ra, kiến trúc tách tầng rõ ràng và có kiểm chứng bằng số liệu. Hạn chế lớn nhất là dữ liệu đánh giá phần lớn do nhóm mô phỏng, giao dịch còn nhập tay, mô hình học máy khác miền dữ liệu, và dashboard mới ở mức trình diễn.");

  // 12. Demo -------------------------------------------------------------------
  pres.addSection({ title: "Demo và hỏi đáp" });
  s = pres.addSlide({ masterName: "DARK_BLANK", sectionTitle: "Demo và hỏi đáp" });
  s.addText("DEMO", { x: M + 0.2, y: 0.55, w: 6, h: 0.9, fontFace: "Cambria", fontSize: 44, bold: true, color: C.background1, margin: 0, isTextBox: true });
  s.addText("8 phút · Swagger UI và trang dashboard", { x: M + 0.2, y: 1.45, w: 9, h: 0.45, fontSize: 18, color: C.accent2, margin: 0, isTextBox: true });
  const demo = [
    ["Khởi động", "docker compose up: migrate, nạp dữ liệu mẫu, chạy server"],
    ["Đăng nhập", "Sinh viên 24520001 lấy JWT, Authorize trên Swagger UI"],
    ["Ghi khoản chi lớn", "POST /transactions/ → số dư, ngân sách, cảnh báo cập nhật"],
    ["Chi vượt số dư", "Trả 400 insufficient_balance, số dư giữ nguyên"],
    ["Phân tích", "GET /analytics/burn-rate/ và /analytics/financial-health/"],
    ["Xuất báo cáo", "GET /analytics/export/ ra Excel, mở trang /dashboard/"],
  ];
  const dw = (W - 2 * M - 0.2 - 0.5) / 2;
  demo.forEach(([h, b], i) => {
    const x = M + 0.2 + Math.floor(i / 3) * (dw + 0.5), y = 2.45 + (i % 3) * 1.4;
    s.addText(String(i + 1), { x, y, w: 0.65, h: 0.65, shape: pres.shapes.OVAL, fill: { color: C.accent2 },
      fontSize: 18, bold: true, color: C.text2, align: "center", valign: "middle", margin: 0, objectName: "demo num " + (i + 1) });
    s.addText([
      { text: h, options: { bold: true, fontSize: 18, color: C.background1, breakLine: true } },
      { text: b, options: { fontSize: 15, color: C.accent5 } },
    ], { x: x + 0.9, y: y - 0.05, w: dw - 0.9, h: 1.1, valign: "top", margin: 0, isTextBox: true, objectName: "demo text " + (i + 1) });
  });
  s.addNotes("Chuyển sang demo khoảng 8 phút. Nhớ để màn hình code ở chế độ sáng và chạy sẵn hệ thống trước khi lên.");

  // 13. Q&A --------------------------------------------------------------------
  s = pres.addSlide({ masterName: "DARK_BLANK", sectionTitle: "Demo và hỏi đáp" });
  s.addText("Q&A", { x: 0, y: 2.4, w: W, h: 1.6, fontFace: "Cambria", fontSize: 88, bold: true, color: C.background1, align: "center", margin: 0, isTextBox: true });
  s.addText("Cảm ơn thầy và các bạn đã lắng nghe", { x: 0, y: 4.1, w: W, h: 0.6, fontSize: 20, color: C.accent2, align: "center", margin: 0, isTextBox: true });
  s.addNotes("Nhóm xin cảm ơn và sẵn sàng trả lời câu hỏi.");

  await pres.writeFile({ fileName: OUT });
  await applyTheme(OUT, THEME);
  console.log("wrote", OUT);
}
build().catch((e) => { console.error(e); process.exit(1); });
