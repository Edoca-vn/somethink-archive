<script type="text/x-dc" data-dc-script="" data-props="{&quot;theme&quot;:{&quot;editor&quot;:&quot;enum&quot;,&quot;options&quot;:[&quot;light&quot;,&quot;dark&quot;],&quot;default&quot;:&quot;light&quot;,&quot;tsType&quot;:&quot;'light' | 'dark'&quot;},&quot;accent&quot;:{&quot;editor&quot;:&quot;color&quot;,&quot;options&quot;:[&quot;#12888d&quot;,&quot;#e4622a&quot;,&quot;#3b6ea8&quot;,&quot;#030213&quot;],&quot;default&quot;:&quot;#12888d&quot;,&quot;tsType&quot;:&quot;string&quot;},&quot;weeksPerColumn&quot;:{&quot;editor&quot;:&quot;enum&quot;,&quot;options&quot;:[&quot;5&quot;,&quot;10&quot;,&quot;13&quot;],&quot;default&quot;:&quot;5&quot;,&quot;tsType&quot;:&quot;string&quot;,&quot;section&quot;:&quot;Bảng đóng góp&quot;},&quot;showAchievements&quot;:{&quot;editor&quot;:&quot;boolean&quot;,&quot;default&quot;:true,&quot;tsType&quot;:&quot;boolean&quot;}}">
class Component extends DCLogic {
  constructor(p) {
    super(p);
    this.state = { year: '4nam', tab: 'tq' };
  }
  rand(seed, n) {
    const out = []; let s = seed >>> 0;
    for (let i = 0; i < n; i++) { s = (1664525 * s + 1013904223) >>> 0; out.push(s / 4294967296); }
    return out;
  }
  ramp() {
    const a = this.props.accent || '#12888d';
    return ['var(--muted)'].concat([26, 48, 72, 100].map(p => 'color-mix(in oklab, ' + a + ' ' + p + '%, var(--muted))'));
  }
  lvl(p) { return p > 0.92 ? 4 : p > 0.7 ? 3 : p > 0.45 ? 2 : p > 0.2 ? 1 : 0; }
  fmt(n) { return n.toLocaleString('vi-VN'); }

  fourYear() {
    const ramp = this.ramp();
    const names = ['Năm nhất', 'Năm hai', 'Năm ba', 'Năm tư'];
    const r = this.rand(20260911, 200);
    let total = 0;
    const blocks = names.map((label, y) => {
      const cells = [];
      for (let w = 0; w < 50; w++) {
        const rv = r[y * 50 + w];
        let f = 0.62 + y * 0.12;
        if (w >= 43) f *= 0.35;
        if ((w >= 14 && w <= 18) || (w >= 35 && w <= 39)) f *= 1.55;
        const lv = this.lvl(rv * f * 1.7);
        const n = lv === 0 ? 0 : Math.round(lv * 3 + rv * 5);
        total += n;
        cells.push({ bg: ramp[lv], title: label + ' · tuần ' + (w + 1) + ' — ' + n + ' đóng góp' });
      }
      return { label: label, cells: cells };
    });
    return { blocks: blocks, total: total };
  }

  yearTotal(year) {
    this._yt = this._yt || {};
    if (this._yt[year] != null) return this._yt[year];
    const r = this.rand(year * 7919, 371);
    let total = 0;
    for (let c = 0; c < 53; c++) {
      for (let d = 0; d < 7; d++) {
        const rv = r[c * 7 + d];
        let f = 0.62 + (year - 2023) * 0.12;
        if (d === 0 || d === 6) f *= 0.45;
        if (c >= 44) f *= 0.4;
        if ((c >= 12 && c <= 16) || (c >= 34 && c <= 38)) f *= 1.5;
        const lv = this.lvl(rv * f * 1.7);
        total += lv === 0 ? 0 : Math.round(lv * 1.6 + rv * 3);
      }
    }
    this._yt[year] = total;
    return total;
  }

  singleYear(year) {
    const ramp = this.ramp();
    const r = this.rand(year * 7919, 371);
    const cells = []; let total = 0;
    for (let c = 0; c < 53; c++) {
      for (let d = 0; d < 7; d++) {
        const rv = r[c * 7 + d];
        let f = 0.62 + (year - 2023) * 0.12;
        if (d === 0 || d === 6) f *= 0.45;
        if (c >= 44) f *= 0.4;
        if ((c >= 12 && c <= 16) || (c >= 34 && c <= 38)) f *= 1.5;
        const lv = this.lvl(rv * f * 1.7);
        const n = lv === 0 ? 0 : Math.round(lv * 1.6 + rv * 3);
        total += n;
        cells.push({ bg: ramp[lv], title: n + ' đóng góp · tuần ' + (c + 1) });
      }
    }
    return { cells: cells, total: total };
  }

  renderVals() {
    const rows = parseInt(this.props.weeksPerColumn || '5', 10);
    const isFour = this.state.year === '4nam';
    const ramp = this.ramp();
    const four = this.fourYear();
    const single = isFour ? null : this.singleYear(parseInt(this.state.year, 10));

    const rowLabels = [];
    for (let i = 0; i < rows; i++) rowLabels.push(rows <= 8 || i % 4 === 0 || i === rows - 1 ? String(i + 1) : '');

    const mNames = ['Th9', 'Th10', 'Th11', 'Th12', 'Th1', 'Th2', 'Th3', 'Th4', 'Th5', 'Th6', 'Th7', 'Th8'];
    const mSpans = [5, 4, 4, 5, 4, 4, 5, 4, 4, 5, 4, 5];
    const monthCols = mNames.map((label, i) => ({ label: label, span: mSpans[i] }));

    const tabBase = 'appearance:none;background:none;border:0;border-bottom:2px solid transparent;padding:12px 14px;font-size:14px;cursor:pointer;color:var(--muted-foreground);font-family:inherit;display:flex;align-items:center';
    const tabOn = 'appearance:none;background:none;border:0;border-bottom:2px solid ' + (this.props.accent || '#12888d') + ';padding:12px 14px;font-size:14px;font-weight:600;cursor:pointer;color:var(--foreground);font-family:inherit;display:flex;align-items:center';

    const yearDefs = [['4nam', '4 năm'], ['2026', '2026'], ['2025', '2025'], ['2024', '2024'], ['2023', '2023']];
    const years = yearDefs.map(([id, label]) => ({
      label: label,
      pick: () => this.setState({ year: id }),
      variant: this.state.year === id ? 'default' : 'ghost'
    }));

    const docs = [
      { name: 'Cuối kỳ CTDL & Giải thuật – 20251', meta: 'IT3011 · HK1 2025–2026 · 12.9k lượt xem', kind: 'Cuối kỳ', up: 515, dl: '2.310' },
      { name: 'Cuối kỳ Giải tích I – 20241', meta: 'MI1111 · HK1 2024–2025 · 8.4k lượt xem', kind: 'Cuối kỳ', up: 342, dl: '1.204' },
      { name: 'Giữa kỳ Đại số tuyến tính – 20232', meta: 'MI1141 · HK2 2023–2024 · 6.1k lượt xem', kind: 'Giữa kỳ', up: 287, dl: '968' },
      { name: 'Vật lý đại cương II (có lời giải)', meta: 'PH1120 · HK2 2024–2025 · 4.9k lượt xem', kind: 'Cuối kỳ', up: 198, dl: '742' },
      { name: 'Bài kiểm tra giữa kỳ Tin học đại cương', meta: 'IT1110 · HK1 2023–2024 · 3.2k lượt xem', kind: 'Giữa kỳ', up: 156, dl: '611' },
      { name: 'Đề thử Xác suất thống kê – bộ 5 đề', meta: 'MI2020 · HK2 2025–2026 · 2.7k lượt xem', kind: 'Ôn tập', up: 134, dl: '528' }
    ];

    return {
      themeClass: this.props.theme === 'dark' ? 'dark' : '',
      accentColor: this.props.accent || '#12888d',
      showBadges: this.props.showAchievements !== false,
      isOverview: this.state.tab === 'tq',
      isDocs: this.state.tab === 'tl',
      tabValue: this.state.tab,
      setTab: (v) => this.setState({ tab: v }),
      tabOverview: () => this.setState({ tab: 'tq' }),
      tabDocs: () => this.setState({ tab: 'tl' }),
      tabTqStyle: this.state.tab === 'tq' ? tabOn : tabBase,
      tabTlStyle: this.state.tab === 'tl' ? tabOn : tabBase,
      isFourYear: isFour,
      isSingleYear: !isFour,
      blocks: four.blocks,
      dayCells: single ? single.cells : [],
      rowsTpl: 'repeat(' + rows + ', auto)',
      rowsFr: 'repeat(' + rows + ', 1fr)',
      colsTpl: 'repeat(' + Math.ceil(50 / rows) + ', minmax(0,1fr))',
      monthCols: monthCols,
      rowLabels: rowLabels,
      heading: isFour
        ? this.fmt([2023, 2024, 2025, 2026].reduce((s, y) => s + this.yearTotal(y), 0)) + ' đóng góp trong 4 năm học'
        : this.fmt(single.total) + ' đóng góp trong năm ' + this.state.year,
      l0: ramp[0], l1: ramp[1], l2: ramp[2], l3: ramp[3], l4: ramp[4],
      years: years,
      docs: docs
    };
  }
}
</script>

