import { useEffect, useState, type ReactNode } from "react";
import { BookOpen, ChevronRight, Plus } from "lucide-react";
import { MaintenanceBanner } from "../app/components/MaintenanceBanner";
import { SiteHeader } from "../app/components/SiteHeader";
import { ScrollToTopButton } from "../app/components/ScrollToTopButton";
import { useAuth } from "../lib/hooks";
import { StudyProfileGate, needsStudyProfile } from "../account/StudyProfileGate";

// Nội dung mục lục. Hai mục cuối viết ở Đợt 13 (11/09/2026) từ bản chốt nghiệp vụ.
//
// 🚨 CỐ Ý KHÔNG in con số nào của thang chấm điểm — không trọng số bốn trục, không trần mỗi tài liệu
// (quyết định người dùng 11/09/2026, giữ nguyên khi Đợt 19 mở thưởng cho mọi loại ngày 17/09/2026). Các
// con số còn là mức TẠM, sẽ hiệu chỉnh bằng biến môi trường sau khi chạy thật; in ra là vừa hứa một thứ
// sắp đổi, vừa dạy người ta tối ưu theo số thay vì theo tài liệu. Nguyên tắc thì nói bằng lời, đầy đủ.
const SECTIONS: { id: string; title: string; body: ReactNode }[] = [
  {
    id: "loai-tai-lieu",
    title: "Các loại tài liệu chấp nhận",
    body: (
      <>
        <p>
          Somethink chấp nhận <span className="font-medium text-gray-800">05 loại tài liệu</span> khác nhau:
        </p>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-3">
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
            <p className="font-medium text-gray-800">
              Đề thi học phần các môn của trường Đại học Khoa học Tự nhiên
            </p>
            <p className="text-xs text-[#0056b3] font-medium mt-1">PDF · JPG · PNG · WEBP</p>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
            <p className="font-medium text-gray-800">
              Giáo trình được thầy cô bộ môn cung cấp hoặc chỉ định sử dụng
            </p>
            <p className="text-xs text-[#0056b3] font-medium mt-1">PDF · DOCX</p>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
            <p className="font-medium text-gray-800">
              Slides được thầy cô bộ môn sử dụng trong giảng dạy
            </p>
            <p className="text-xs text-[#0056b3] font-medium mt-1">PDF · PPTX</p>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
            <p className="font-medium text-gray-800">
              Ghi chép lí thuyết, bài tập hàng tuần của bạn
            </p>
            <p className="text-xs text-[#0056b3] font-medium mt-1">Scan PDF · *.py · *.ipynb · *.java</p>
          </div>
          <div className="bg-gray-50 border border-gray-200 rounded-lg p-4">
            <p className="font-medium text-gray-800">
              Đường dẫn tới các tài liệu internet hữu ích liên quan trực tiếp tới môn học trên lớp
            </p>
            <p className="text-xs text-[#0056b3] font-medium mt-1">link · url</p>
          </div>
        </div>
      </>
    ),
  },
  {
    id: "cach-thuc",
    title: "Cách thức đóng góp",
    body: (
      <>
        <p>Có 2 cách để bắt đầu đóng góp:</p>
        <ul className="list-disc pl-5 mt-2 space-y-1 marker:text-[#0056b3]">
          <li>
            Bấm nút{" "}
            <span className="inline-flex w-4 h-4 rounded-full bg-[#0056b3] items-center justify-center align-middle">
              <Plus size={10} strokeWidth={3} className="text-white" />
            </span>{" "}
            ở góc dưới bên phải màn hình, ở bất kỳ đâu trên trang web.
          </li>
          <li>
            Hoặc vào khoa của bạn ở thanh menu ngang, tìm đến môn học bạn muốn đóng góp, vào môn
            đó và bấm nút &quot;Đóng góp tài liệu&quot;.
          </li>
        </ul>
        <p className="mt-4">Sau đó thực hiện theo các bước:</p>
        <ol className="list-decimal pl-5 mt-2 space-y-3">
          <li>
            <span className="font-medium text-gray-800">Chọn loại tài liệu</span> — Đề thi, Giáo
            trình, Slides hoặc Notes/Code.
          </li>
          <li>
            <span className="font-medium text-gray-800">Upload file tài liệu.</span>
            <ul className="list-disc pl-5 mt-1 space-y-1 marker:text-[#0056b3]">
              <li>Đề thi: có thể chọn và tải lên nhiều môn học cùng lúc. Với các đề kiểm tra thường xuyên, v.v có thể coi như đề giữa kì.</li>
              <li>
                Giáo trình / Slides / Notes-Code: mỗi lượt chỉ một môn học; có thể tải nhiều file
                nếu bộ tài liệu gồm nhiều phần và nhớ sắp xếp file theo đúng thứ tự chương trước
                khi tải lên.
              </li>
              <li>
                Link: sao chép link vào. Với link Drive, đảm bảo mở quyền truy cập cho mọi người
                (khuyến nghị để ở chế độ chỉ xem/nhận xét). Với các link ngoài, khuyến nghị dẫn
                thẳng tới trang trình bày nội dung, hạn chế dẫn tới các trang landing page hay
                portfolio...
              </li>
            </ul>
          </li>
          <li>
            <span className="font-medium text-gray-800">Chờ AI tự động nhận diện</span> môn học và
            các thông tin liên quan.
          </li>
          <li>
            <span className="font-medium text-gray-800">Kiểm tra và xác nhận</span> kết quả, sửa
            lại nếu có sai sót.
          </li>
          <li>
            <span className="font-medium text-gray-800">Tải lên</span> — hoàn tất đóng góp.
          </li>
        </ol>
        <p className="mt-4">
          Hãy để lại feedback nếu cảm thấy cần thiết, đó cũng là một hình thức đóng góp khác mà
          đội ngũ rất trân trọng!
        </p>
      </>
    ),
  },
  {
    id: "quyen-loi",
    title: "Quyền lợi của người đóng góp",
    body: (
      <>
        {/* Chatbot mới chỉ đọc ĐỀ THI (17/09/2026) — đừng viết "mọi tài liệu vào kho để chatbot đọc". */}
        <p>
          Mọi đóng góp đều <span className="font-medium text-gray-800">được nhận và được ghi danh</span>:
          tên (hoặc bí danh) của bạn hiện cùng tài liệu trong thư viện môn học. Đề thi còn được đưa vào
          kho để chatbot đọc khi sinh viên khác hỏi bài.
        </p>
        <p className="mt-3">
          Tài liệu được duyệt, thuộc bất kỳ loại nào, còn có thể được thưởng{" "}
          <span className="font-medium text-gray-800">quota token</span> — phần hạn mức dùng để hỏi
          chatbot, cộng thêm vào hạn mức miễn phí mỗi kỳ và không hết hạn theo kỳ.
        </p>

        <div className="mt-4 border-l-2 border-[#0056b3] bg-[#0056b3]/5 px-4 py-3">
          <p className="font-medium text-gray-800">Thưởng không phải là cam kết</p>
          <p className="mt-1">
            Hệ thống không hứa rằng mọi đóng góp đều có thưởng. Đóng góp thì luôn được nhận và được
            ghi danh; thưởng quota là phần thêm và do admin quyết định.
          </p>
        </div>

        <p className="mt-4">
          <span className="font-medium text-gray-800">Hệ thống gợi ý, admin quyết.</span> Các bước tự
          động — nhận diện môn học, dò trùng lặp — chỉ gắn nhãn sẵn. Admin xem tài liệu, đánh giá
          thêm những gì máy không tự thấy được, rồi hệ thống đưa ra một mức đề xuất. Admin quyết mức
          thực cấp, và phải ghi rõ lý do mỗi khi quyết khác mức đề xuất.
        </p>

        <p className="mt-4">Bốn điều làm nên mức thưởng của một đề thi:</p>
        <ul className="list-disc pl-5 mt-2 space-y-1 marker:text-[#0056b3]">
          <li>
            <span className="font-medium text-gray-800">Đề chưa ai có.</span> Đây là điều nặng nhất.
            Một đề đã có trong kho thì phần thưởng thuộc về người nộp đầu tiên; người nộp sau trong
            vòng 24 giờ vẫn còn một phần. Đề của các năm học đã lâu được nhận với mức thấp hơn.
          </li>
          <li>
            <span className="font-medium text-gray-800">Ảnh rõ và đủ trang.</span> Chụp thẳng, đủ
            sáng, không cắt mất phần nào của đề.
          </li>
          <li>
            <span className="font-medium text-gray-800">Nội dung nạp vào AI gần như nguyên vẹn.</span>{" "}
            Trước khi đề vào kho cho chatbot đọc, admin rà lại phần chữ hệ thống đọc được từ ảnh. Ảnh
            rõ và không có chữ viết đè lên đề thì gần như không phải chỉnh gì.
          </li>
          <li>
            <span className="font-medium text-gray-800">Thông tin đề điền đủ và đúng.</span> Năm học,
            học kỳ và loại đề là ba trường bắt buộc — thiếu hoặc sai thì chatbot không tìm ra tài liệu
            khi sinh viên lọc theo kỳ.
          </li>
        </ul>

        <p className="mt-4">Với giáo trình và slides, mức thưởng tính cho từng phần tài liệu:</p>
        <ul className="list-disc pl-5 mt-2 space-y-1 marker:text-[#0056b3]">
          <li>
            <span className="font-medium text-gray-800">Tài liệu chưa có trong kho.</span> Tài liệu đã
            có người đóng góp trước thì phần thưởng thuộc về người đóng góp đầu tiên, kể cả khi bản đó
            được đăng ở môn học khác.
          </li>
          <li>
            <span className="font-medium text-gray-800">Bản rõ và đủ trang.</span> Bản quét hoặc tệp
            gốc đọc rõ, không mờ, không cắt mất trang nào so với tài liệu gốc.
          </li>
          <li>
            <span className="font-medium text-gray-800">Chia phần hợp lý.</span> Mỗi phần nên là một
            chương hoặc một bài trọn vẹn. Tài liệu bị chia nhỏ hơn mức đó được thưởng thấp hơn.
          </li>
        </ul>

        <p className="mt-4">Với ghi chép, code và đường link, admin đánh giá mức hữu ích cho môn học:</p>
        <ul className="list-disc pl-5 mt-2 space-y-1 marker:text-[#0056b3]">
          <li>
            <span className="font-medium text-gray-800">Tài liệu chưa có trong kho.</span> Cùng một
            đường link đăng lại, dù được chia sẻ theo cách khác, vẫn tính là đã có.
          </li>
          <li>
            <span className="font-medium text-gray-800">Hữu ích cho môn học.</span> Tài liệu càng sát
            nội dung môn và càng dùng được cho việc học thì mức thưởng càng cao.
          </li>
          <li>
            <span className="font-medium text-gray-800">Link mở được.</span> Hãy mở quyền xem cho mọi
            người có đường link. Link hỏng hoặc phải xin quyền truy cập thì không được thưởng.
          </li>
        </ul>

        <p className="mt-4">
          Sau khi admin duyệt, bạn xem được trạng thái từng tài liệu, mức thưởng và lý do tại trang{" "}
          <a href="/profile?tab=tai-lieu" className="text-[#0056b3] hover:underline font-medium">
            Hồ sơ của tôi
          </a>
          . Trong lúc còn chờ duyệt thì chưa có đánh giá nào để hiện — hệ thống chưa chắc đúng, và
          admin mới là người chốt.
        </p>
      </>
    ),
  },
  {
    id: "quy-dinh",
    title: "Quy định & lưu ý",
    body: (
      <>
        <p>
          <span className="font-medium text-gray-800">Tài liệu luôn được nhận, chỉ phần thưởng mới bị
          chặn.</span> Những trường hợp dưới đây vẫn vào kho nếu hữu ích, nhưng không được thưởng quota:
        </p>
        <p className="mt-3">Với đề thi:</p>
        <ul className="list-disc pl-5 mt-1 space-y-1 marker:text-[#0056b3]">
          <li>Không phải đề thi của trường Đại học Khoa học Tự nhiên.</li>
          <li>Không phải đề thi thật: bài tập, đề cương, đề thử, đề tự soạn.</li>
          <li>Tệp gộp nhiều đề nhưng không theo quy ước ở mục ngay dưới đây.</li>
        </ul>
        <p className="mt-3">Với giáo trình, slides, ghi chép, code và đường link:</p>
        <ul className="list-disc pl-5 mt-1 space-y-1 marker:text-[#0056b3]">
          <li>Không phải tài liệu học tập.</li>
          <li>Đường link không mở được, hoặc phải xin quyền mới xem được.</li>
        </ul>
        <p className="mt-3">
          Với mọi loại tài liệu: tài liệu hữu ích nhưng nằm ngoài phạm vi thưởng của đợt này.
        </p>
        <p className="mt-3">
          Đề tự chế là chuyện khác hẳn: khi có kết luận một tài liệu là đề không có thật, tài khoản
          đăng sẽ bị chặn khỏi hệ thống.
        </p>

        <p className="mt-5 font-medium text-gray-800">Gộp nhiều đề vào một tệp</p>
        <p className="mt-1">
          Chúng tôi <span className="font-medium text-gray-800">không khuyến khích</span> gộp nhiều đề
          khác nhau vào cùng một tệp PDF. Hệ thống xử lý mỗi tệp như một đề duy nhất, nên tệp gộp sẽ
          chỉ mang một bộ thông tin. Nếu bạn vẫn muốn gộp, tệp đó cần thoả các điều kiện sau:
        </p>
        <ul className="list-disc pl-5 mt-2 space-y-1 marker:text-[#0056b3]">
          <li>Các đề trong tệp phải thuộc <span className="font-medium text-gray-800">cùng một môn học</span>.</li>
          <li>Chỉ toàn đề giữa kỳ thì chọn <span className="font-medium text-gray-800">Giữa kỳ</span>; chỉ toàn đề cuối kỳ thì chọn <span className="font-medium text-gray-800">Cuối kỳ</span>.</li>
          <li>
            Có cả hai loại thì chọn <span className="font-medium text-gray-800">Giữa kỳ</span> — sinh
            viên ôn giữa kỳ trước, phân vào cuối kỳ là tới tận cuối kỳ họ mới thấy tệp và bỏ lỡ phần
            đề giữa kỳ nằm trong đó.
          </li>
          <li>Năm học chọn <span className="font-medium text-gray-800">năm lớn nhất</span> trong các đề có trong tệp.</li>
          <li>
            Luôn điền <span className="font-medium text-gray-800">Mô tả</span> nói rõ tệp gồm những
            năm học nào và những loại đề nào.
          </li>
        </ul>
        <p className="mt-3">
          Tệp gộp được xét thưởng <span className="font-medium text-gray-800">một lần duy nhất</span>,
          và chỉ tính là đề mới nếu <span className="font-medium text-gray-800">đề ở trang đầu tiên</span>{" "}
          thoả các điều kiện thưởng.
        </p>

        <p className="mt-5 font-medium text-gray-800">Sau khi tài liệu đã được duyệt</p>
        <p className="mt-1">
          Đề thi đã vào thư viện, và mọi tài liệu đang được thưởng quota, thì bạn không tự gỡ được nữa,
          vì thưởng quota gắn với tài liệu đó. Các tài liệu khác vẫn ngừng chia sẻ được bất cứ lúc nào.
        </p>

        {/* Kháng nghị (Đợt 14). Cố ý KHÔNG nhắc mức trần thưởng và KHÔNG nhắc chuyện thu hồi (Đợt 18.2 đã đổi
            luật: phần đã tiêu thành nợ, không còn "không truy thu"). */}
        <p className="mt-5 font-medium text-gray-800">Khi bạn thấy quyết định chưa đúng</p>
        <p className="mt-1">
          Trên thẻ tài liệu ở{" "}
          <a href="/profile?tab=tai-lieu" className="text-[#0056b3] hover:underline font-medium">
            Hồ sơ của tôi
          </a>
          , dòng <span className="font-medium text-gray-800">Đã xảy ra nhầm lẫn?</span> mở một lá thư gửi
          ADMIN Somethink. Bạn tự viết tiêu đề và nội dung: quyết định nào chưa đúng, và vì sao.
        </p>
        <p className="mt-3">
          Kháng nghị được với tài liệu không được duyệt, tài liệu đã bị gỡ khỏi thư viện, và tài liệu đã
          vào thư viện có quyết định thưởng bạn cho là chưa đúng. Mỗi quyết định chỉ kháng nghị được{" "}
          <span className="font-medium text-gray-800">một lần</span>, và câu trả lời hiện ngay trên thẻ tài
          liệu đó.
        </p>
        <p className="mt-3">
          Tài liệu bị từ chối vì một lỗi sửa được, như ảnh mờ hay thiếu trang, thì nộp lại bản mới sẽ nhanh
          hơn gửi kháng nghị.
        </p>
      </>
    ),
  },
];

function scrollToSection(id: string) {
  document.getElementById(id)?.scrollIntoView({ behavior: "smooth", block: "start" });
}

// Trang /contribute: hướng dẫn đóng góp + quyền lợi contributor. Dùng header đầy đủ (SiteHeader)
// thay vì header rút gọn của các trang standalone khác — người dùng chọn vậy để có thể điều
// hướng tiếp từ đây, khác với /account hay /chat vốn là các luồng khép kín.
export default function ContributePage() {
  const { user, logout, saveStudyProfile } = useAuth();
  const [activeId, setActiveId] = useState(SECTIONS[0].id);

  // Scroll-spy: tô đậm mục lục theo section đang ở gần đầu khung nhìn (dưới header sticky).
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          if (entry.isIntersecting) setActiveId(entry.target.id);
        }
      },
      { rootMargin: "-96px 0px -70% 0px", threshold: 0 }
    );
    for (const s of SECTIONS) {
      const el = document.getElementById(s.id);
      if (el) observer.observe(el);
    }
    return () => observer.disconnect();
  }, []);

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <MaintenanceBanner />
      <SiteHeader user={user} onLogout={logout} active="contribute" />

      {/* ── Hero ── */}
      {/* Navy pha từ #0056b3 (38%/14% + đen), viết cứng thay vì color-mix(): Lightning CSS (build
          của Vite) tách color-mix() ra thành fallback @supports, và biến CSS custom property
          --app-brand không sống sót qua bước đó (xem theme.css) — hero sẽ trong suốt nếu dùng var(). */}
      <div style={{ background: "linear-gradient(135deg, #002144 0%, #000c19 100%)" }}>
        <div className="max-w-screen-xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
          {/* Breadcrumb */}
          <div className="flex items-center gap-1.5 text-xs text-white/60 mb-5">
            <a href="/" className="hover:text-white transition-colors">Trang chủ</a>
            <ChevronRight size={12} />
            <span className="text-white/90">Đóng góp</span>
          </div>

          <div className="flex items-center gap-3 mb-4">
            <div className="w-11 h-11 rounded-lg bg-white/10 flex items-center justify-center flex-shrink-0">
              <BookOpen size={20} className="text-white" />
            </div>
            <span className="inline-flex items-center px-2.5 py-1 rounded-full text-xs font-medium bg-white/10 text-white/90 border border-white/15">
              Đóng góp như nào? Và tôi nhận được gì?
            </span>
          </div>

          <h1 className="text-3xl sm:text-4xl font-bold text-white tracking-tight mb-2">
            Chương trình đóng góp
          </h1>
          <p className="text-sm sm:text-base text-white/70 max-w-2xl">
            Hướng dẫn đóng góp tài liệu siêu nhanh bằng AI, và quyền lợi dành cho người đóng góp. 
          </p>
        </div>
      </div>

      {/* ── Body ── */}
      <div className="flex-1">
        <div className="max-w-screen-xl mx-auto px-4 sm:px-6 py-10 flex flex-col lg:flex-row gap-8">
          {/* Mục lục */}
          <aside className="w-full lg:w-64 flex-shrink-0">
            <div className="lg:sticky lg:top-[104px] bg-white border border-gray-200 rounded p-4">
              <p className="text-xs font-semibold text-gray-500 tracking-wide uppercase mb-3">
                Mục lục
              </p>
              <nav className="space-y-1">
                {SECTIONS.map((s, i) => {
                  const isActive = activeId === s.id;
                  return (
                    <a
                      key={s.id}
                      href={`#${s.id}`}
                      onClick={(e) => { e.preventDefault(); scrollToSection(s.id); }}
                      className={`flex items-center gap-3 px-2 py-2 rounded text-sm transition-colors ${
                        isActive ? "text-[#0056b3] font-medium" : "text-gray-500 hover:text-[#0056b3]"
                      }`}
                    >
                      <span
                        className={`flex-shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-xs font-semibold ${
                          isActive ? "bg-[#0056b3] text-white" : "border border-gray-200 text-gray-500"
                        }`}
                      >
                        {i + 1}
                      </span>
                      {s.title}
                    </a>
                  );
                })}
              </nav>
            </div>
          </aside>

          {/* Nội dung */}
          <div className="flex-1 min-w-0 space-y-10">
            {SECTIONS.map((s, i) => (
              <section key={s.id} id={s.id} className="scroll-mt-24">
                <div className="flex items-center gap-3 mb-3">
                  <span className="flex-shrink-0 w-8 h-8 rounded-full bg-[#0056b3] text-white flex items-center justify-center text-sm font-semibold">
                    {i + 1}
                  </span>
                  <h2 className="text-xl font-semibold text-gray-800">{s.title}</h2>
                </div>
                <div className="pl-11 text-sm text-gray-700 leading-relaxed">{s.body}</div>
              </section>
            ))}
          </div>
        </div>
      </div>

      {/* Trang không có nút "+" nên nút lên đầu nằm sát góc. */}
      <ScrollToTopButton className="bottom-6 right-6" />

      {needsStudyProfile(user) && <StudyProfileGate user={user} onSave={saveStudyProfile} />}
    </div>
  );
}
