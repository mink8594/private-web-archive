#!/usr/bin/env python3
"""Static regression checks for the public archive calendar and replay UI."""
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
INDEX=(ROOT/"index.html").read_text(encoding="utf-8")
REPLAY=(ROOT/"replay.html").read_text(encoding="utf-8")
README=(ROOT/"README.md").read_text(encoding="utf-8")
COMPARE=(ROOT/"compare.html").read_text(encoding="utf-8")

class ArchiveUITests(unittest.TestCase):
    def test_calendar_has_no_removed_address_bar_references(self):
        self.assertNotIn('id="homeUrl"', INDEX)
        self.assertNotIn("getElementById('homeUrl')", INDEX)
        self.assertNotIn("homeGo", INDEX)

    def test_calendar_shows_copy_counts_and_archive_summary(self):
        self.assertIn("a-z0-9-]+)?", INDEX)
        self.assertIn("const byDate=new Map()", INDEX)
        self.assertIn("className='day-count'", INDEX)
        self.assertIn("Liczba kopii: "+"'+copies.length", INDEX)
        self.assertIn("Najnowsza migawka: "+"'+latest", INDEX)

    def test_calendar_day_opens_latest_daily_snapshot_directly(self):
        self.assertIn("https://taniecerotycznygdansk.pl/grafik.htm", INDEX)
        self.assertIn("const copies=archives.filter(x=>x.date===a.date)", INDEX)
        self.assertIn("ty.localeCompare(tx)||y.name.localeCompare(x.name)", INDEX)
        self.assertIn("replayLink(latest,", INDEX)
        self.assertNotIn('id="snapshotDialog"', INDEX)
        self.assertNotIn("showModal()", INDEX)
        self.assertNotIn("snapshot-option", INDEX)

    def test_compact_calendar_layout_is_responsive(self):
        self.assertIn("grid-template-columns:repeat(6,minmax(0,1fr))", INDEX)
        self.assertIn("@media(max-width:1000px)", INDEX)
        self.assertIn("@media(max-width:700px)", INDEX)
        self.assertIn("@media(max-width:540px)", INDEX)
        self.assertIn("@media(max-width:380px)", INDEX)
        self.assertNotIn(".day{min-height:39px}", INDEX)
        self.assertNotIn(".day{aspect-ratio:1/1;min-width:0;min-height:39px", INDEX)

    def test_replay_removes_duplicate_address_bar_but_keeps_archive_navigation(self):
        self.assertNotIn('id="pageUrl"', REPLAY)
        self.assertNotIn('id="go"', REPLAY)
        self.assertNotIn("urlInput", REPLAY)
        self.assertIn('id="archiveHome"', REPLAY)
        self.assertIn('id="prev"', REPLAY)
        self.assertIn('id="next"', REPLAY)
        self.assertIn('id="viewerHost"', REPLAY)
        self.assertIn("flex:1 1 auto;width:100%;height:auto;min-height:0", REPLAY)
        self.assertIn("grid-template-columns:repeat(12,minmax(0,1fr))", REPLAY)
        self.assertIn("id=\"snapshotSelect\"", REPLAY)
        self.assertIn("id=\"historyToggle\"", REPLAY)
        self.assertIn("id=\"compareToggle\"", REPLAY)
        self.assertIn("id=\"themeToggle\"", REPLAY)

    def test_replay_shows_copy_ordinal_and_keyboard_navigation(self):
        self.assertIn("sameDay.indexOf(active)+1", REPLAY)
        self.assertIn("sameDay.length", REPLAY)
        self.assertIn("e.key==='ArrowLeft'", REPLAY)
        self.assertIn("e.key==='ArrowRight'", REPLAY)
        self.assertIn("flex-wrap:wrap", REPLAY)
        self.assertIn("@media(max-width:520px)", REPLAY)
        self.assertIn("body{display:flex;flex-direction:column;overflow:hidden}", REPLAY)

    def test_timeline_has_accessible_month_controls_and_copy_counts(self):
        self.assertIn("className='month'", REPLAY)
        self.assertIn("setAttribute('aria-label'", REPLAY)
        self.assertIn("subset.length?", REPLAY)

    def test_timeline_markers_open_individual_snapshots(self):
        self.assertIn("className='month-copy'", REPLAY)
        self.assertIn("bar.addEventListener('click',()=>openAt(items.indexOf(x),pageUrl()))", REPLAY)
        self.assertIn("Otwórz migawkę:", REPLAY)
        self.assertIn("subset.slice().sort", REPLAY)
        self.assertIn("month-bars", REPLAY)

    def test_replay_embed_hides_redundant_navigation_toolbar(self):
        self.assertIn("viewer.setAttribute('embed','replayonly')", REPLAY)
        self.assertNotIn("viewer.setAttribute('embed','default')", REPLAY)

    def test_replay_page_history_compare_and_dark_mode(self):
        self.assertIn("catalog.json", REPLAY)
        self.assertIn("m.pages||[]", REPLAY)
        self.assertIn("compare.html", REPLAY)
        self.assertIn("archive-theme", REPLAY)

    def test_compare_page_has_two_replay_panels(self):
        self.assertIn("leftViewer", COMPARE)
        self.assertIn("rightViewer", COMPARE)
        self.assertIn("catalog.json", COMPARE)

    def test_replay_page_picker_and_keyboard_shortcuts(self):
        self.assertIn('id="pageSelect"', REPLAY)
        self.assertIn("function renderPageSelect()", REPLAY)
        self.assertIn("localStorage.setItem('archive-last-url',currentUrl)", REPLAY)
        self.assertIn("localStorage.getItem('archive-last-url')", REPLAY)
        self.assertIn("e.key.toLowerCase()==='k'", REPLAY)
        self.assertIn("e.key==='Escape'", REPLAY)
        self.assertIn("e.key==='Home'", REPLAY)
        self.assertIn("tb.localeCompare(ta)", REPLAY)
        self.assertIn("b.name.match(/-(\\d+)\\.wacz$/)", REPLAY)
        self.assertIn("a.name.match(/-(\\d+)\\.wacz$/)", REPLAY)

    def test_compare_has_shared_page_picker_and_swap(self):
        self.assertIn('id="pageSelect"', COMPARE)
        self.assertIn('id="swap"', COMPARE)
        self.assertIn("function fillPages()", COMPARE)
        self.assertIn("common.length", COMPARE)
        self.assertIn("setAttribute('embed','replayonly')", COMPARE)

    def test_replay_search_audit_details_and_contextual_help(self):
        self.assertIn('id="pageQuickSearch"', REPLAY)
        self.assertIn('id="pageSuggestions"', REPLAY)
        self.assertIn("currentPages()", REPLAY)
        self.assertIn("Ta podstrona nie występuje w wybranej migawce.", REPLAY)
        self.assertIn("id=\"coverageDetailsToggle\"", REPLAY)
        self.assertIn("wynik audytu dotyczy całego dnia", REPLAY)
        self.assertIn("Nie można potwierdzić kompletności tej konkretnej kopii", REPLAY)
        self.assertIn('id="helpDialog"', REPLAY)
        self.assertIn("archive-last-file", REPLAY)

    def test_replay_warns_when_external_revisit_source_is_not_verified(self):
        self.assertIn("revisit.externalCount", REPLAY)
        self.assertIn("zweryfikowanej zależności MultiWACZ", REPLAY)
        self.assertIn("Nierozwiązane zależności revisit", REPLAY)

    def test_compare_slider_audit_help_and_preferences(self):
        self.assertIn("slider-mode", COMPARE)
        self.assertIn('id="revealControl"', COMPARE)
        self.assertIn("clip-path:inset", COMPARE)
        self.assertIn("archive-compare-left", COMPARE)
        self.assertIn("archive-compare-right", COMPARE)
        self.assertIn("archive-compare-view", COMPARE)
        self.assertIn("archive-compare-reveal", COMPARE)
        self.assertIn('id="helpDialog"', COMPARE)
        self.assertIn("audyt dnia kompletny", COMPARE)
        self.assertIn("embed=\"replayonly\"", COMPARE)

    def test_replay_history_lists_individual_capture_snapshots(self):
        self.assertIn("matches.slice(0,60)", REPLAY)
        self.assertIn("m.name", REPLAY)
        self.assertIn("fmtTime(m.capturedAt)", REPLAY)
        self.assertNotIn("const daily=new Map()", REPLAY)

    def test_wacz_integrity_and_change_summary_are_visible(self):
        self.assertIn("m.qualityStatus", REPLAY)
        self.assertIn("m.qualityChecks", REPLAY)
        self.assertIn("WARC gzip", REPLAY)
        self.assertIn("id=\"changeSummary\"", COMPARE)
        self.assertIn("Dodane podstrony w B", COMPARE)
        self.assertIn("Nieobecne podstrony w B", COMPARE)
        self.assertIn("pageTextHashes", COMPARE)
        self.assertIn("resourceHashes", COMPARE)
        self.assertIn("x.replaySource", COMPARE)
        self.assertIn("meta(items[index].name).replaySource", REPLAY)
        self.assertIn("Zasoby ze zmienioną zawartością (SHA-256)", COMPARE)
        self.assertIn("const ap=new Set(a?.pages||[])", COMPARE)

    def test_replay_exposes_safe_load_status_and_missing_page_fallback(self):
        self.assertIn('id="viewerStatus"', REPLAY)
        self.assertIn("safeArchivedUrl", REPLAY)
        self.assertIn("const allowedHosts=new Set(['taniecerotycznygdansk.pl','www.taniecerotycznygdansk.pl'])", REPLAY)
        self.assertIn("isAllowedArchivedUrl", REPLAY)
        self.assertIn("!u.username&&!u.password&&!u.port", REPLAY)
        self.assertIn("filter(isAllowedArchivedUrl)", REPLAY)
        self.assertIn("Ta podstrona nie występuje w wybranej migawce.", REPLAY)
        self.assertIn("viewerFallback", REPLAY)
        self.assertIn('id="viewerRetry"', REPLAY)
        self.assertIn("viewerRetry.addEventListener('click',()=>openAt(current,currentUrl))", REPLAY)
        self.assertIn("Migawka została przekazana do ReplayWeb.page", REPLAY)
        self.assertNotIn("host.addEventListener('load'", REPLAY)
        self.assertIn('role="status" aria-live="polite"', REPLAY)

    def test_compare_validates_domain_and_distinguishes_unknown_hashes(self):
        self.assertIn("safeArchivedUrl", COMPARE)
        self.assertIn("Nieprawidłowy adres podstrony", COMPARE)
        self.assertIn("const allowedHosts=new Set(['taniecerotycznygdansk.pl','www.taniecerotycznygdansk.pl'])", COMPARE)
        self.assertIn("isAllowedArchivedUrl", COMPARE)
        self.assertIn("!u.username&&!u.password&&!u.port", COMPARE)
        self.assertIn("brak danych: '+textUnknown", COMPARE)
        self.assertIn("brak danych: '+resourceUnknown", COMPARE)
        self.assertIn('id="leftState"', COMPARE)
        self.assertIn('id="rightState"', COMPARE)

    def test_calendar_remembers_position_and_has_latest_snapshot_action(self):
        self.assertIn('id="latestArchive"', INDEX)
        self.assertIn("archive-calendar-year", INDEX)
        self.assertIn("archive-calendar-date", INDEX)
        self.assertIn("najnowsza kopia: '+captureLabel", INDEX)
        self.assertIn("aria-pressed", INDEX)
        self.assertIn("button.setAttribute('aria-pressed',String(dark))", REPLAY)
        self.assertIn("button.setAttribute('aria-pressed',String(dark))", COMPARE)
        self.assertIn("pozostałe '+(urls.length-limit)+' pominięto", COMPARE)

    def test_readme_matches_removed_home_address_bar(self):
        self.assertNotIn("Strona główna ma pasek adresu i przycisk Go", README)
        self.assertNotIn("Po kliknięciu Go na stronie głównej", README)

if __name__=="__main__":
    unittest.main(verbosity=2)
