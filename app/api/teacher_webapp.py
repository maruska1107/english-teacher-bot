# ruff: noqa: E501
import json
from html import escape
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse

from app.api.cabinet import CABINET_SWITCH_SCRIPT
from app.api.dashboard import DASHBOARD_CSS, DASHBOARD_JS, cabinet_header
from app.demo_lesson import demo_lesson_data
from app.telegram.messages import ZOOM_RECORDING_GUIDE_URL, ZOOM_RECORDING_NOTE, ZOOM_RECORDING_STEPS
from app.telegram.webapp_links import TEACHER_DEMO_PATH

router = APIRouter()

STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
LESSON_SCRIPT = (STATIC_DIR / "teacher_lessons.js").read_text(encoding="utf-8")
PROFILE_SCRIPT = (STATIC_DIR / "teacher_profiles.js").read_text(encoding="utf-8")
DEMO_SCRIPT = (STATIC_DIR / "teacher_demo.js").read_text(encoding="utf-8")

HOME_SCRIPT = (STATIC_DIR / "teacher_home.js").read_text(encoding="utf-8")
THEME_STYLE = (STATIC_DIR / "webapp_theme.css").read_text(encoding="utf-8")

STYLE = """
* { box-sizing: border-box; }
[hidden], .hidden { display: none !important; }
html { min-height: 100%; -webkit-text-size-adjust: 100%; scrollbar-gutter: stable; }
@supports not (scrollbar-gutter: stable) {
  html { overflow-y: scroll; }
}
body { margin: 0; background: var(--page-bg); color: var(--text);
  font-family: var(--sans); font-size: 16px; line-height: 1.5; }
button, input, textarea { font: inherit; -webkit-tap-highlight-color: transparent; }
button { min-height: 44px; border: 1px solid var(--border); border-radius: 13px; padding: 11px 16px;
  background: var(--surface); color: var(--text); font-weight: 600; cursor: pointer; touch-action: manipulation; }
button:disabled { opacity: .46; cursor: not-allowed; }
button:focus-visible, a:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }
button:active:not(:disabled) { transform: translateY(1px); }
.icon { width: 22px; height: 22px; flex-shrink: 0; stroke: currentColor; fill: none; stroke-width: 1.7;
  stroke-linecap: round; stroke-linejoin: round; vertical-align: middle; }
.page { width: min(100%, 760px); margin: 0 auto; padding: 0 20px calc(110px + env(safe-area-inset-bottom)); }
.app-header { display: flex; align-items: center; gap: 12px; padding: 24px 0 17px; margin-bottom: 24px; border-bottom: 1px solid var(--border); }
.brand-mark { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 11px;
  color: #fff; background: var(--primary); box-shadow: var(--accent-shadow); }
.brand-mark .icon { width: 25px; height: 25px; }
.brand-name { font: 700 24px/1.05 var(--serif); letter-spacing: -.55px; }
.brand-caption { font-size: 12px; color: var(--muted); margin-top: 3px; }
.workspace-label { margin-left: auto; font-size: 11px; color: var(--primary-soft-text);
  background: var(--primary-soft); padding: 6px 9px; border-radius: 8px; }
h1, h2, h3, p { overflow-wrap: anywhere; }
h1 { margin: 0; font: 700 clamp(28px, 6vw, 36px)/1.12 var(--serif); letter-spacing: -.8px; }
h2 { margin: 0 0 10px; font: 700 22px/1.25 var(--serif); letter-spacing: -.35px; }
h3 { margin: 18px 0 8px; font-size: 17px; }
p { margin: 0 0 14px; }
.lead { color: var(--muted); font-size: 14px; line-height: 1.6; margin-bottom: 16px; }
.section-heading { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin: 0 0 22px; }
.section-heading p { color: var(--muted); font-size: 14px; margin: 7px 0 0; }
.heading-line { display: flex; align-items: center; gap: 10px; }
.count-pill { display: inline-flex; min-width: 25px; justify-content: center; border-radius: 8px;
  padding: 2px 7px; font-size: 12px; font-weight: 650; color: var(--primary-soft-text); background: var(--primary-soft); }
.section-add { display: inline-flex; align-items: center; gap: 5px; padding: 10px 12px; font-size: 14px; }
.primary { background: var(--primary); color: #fff; border-color: var(--primary); box-shadow: 0 4px 10px rgba(118, 36, 62, 0.12); }
.secondary { background: var(--primary-soft); color: var(--primary-soft-text); border-color: transparent; }
.danger { background: var(--danger-bg); color: var(--danger-text); border-color: var(--danger-border); }
.ghost { background: transparent; color: var(--muted); border-color: var(--border); }
.panel, .card { padding: 20px; margin: 0 0 16px; background: var(--surface); border: 1px solid var(--border); border-radius: 15px; }
.profile-list { display: grid; gap: 10px; }
.profile-card { display: flex; width: 100%; align-items: center; gap: 14px; text-align: left;
  padding: 17px 16px; border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }
.profile-card:hover { border-color: var(--primary); }
.profile-avatar { width: 48px; height: 48px; display: grid; place-items: center; flex-shrink: 0;
  border-radius: 16px; background: var(--primary-soft); color: var(--primary-soft-text); font-size: 18px; font-weight: 650; }
.profile-card:nth-child(3n+2) .profile-avatar { background: var(--known-bg); color: var(--known-text); }
.profile-card:nth-child(3n+3) .profile-avatar { background: var(--learning-bg); color: var(--learning-text); }
.profile-info { flex: 1; min-width: 0; }
.profile-info h2 { font: 650 16px/1.4 var(--sans); margin: 0 0 3px; letter-spacing: -.15px; }
.profile-info span { font-size: 13px; font-weight: 400; color: var(--muted); }
.profile-card > .icon { width: 19px; color: var(--muted); }
.profile-meta { display: flex; gap: 8px; flex-wrap: wrap; margin: 8px 0; }
.badge { display: inline-flex; padding: 4px 9px; border-radius: 8px; font-size: 12px; font-weight: 600; }
.badge-new { color: var(--known-text); background: var(--known-bg); }
.badge-muted { color: var(--primary-soft-text); background: var(--primary-soft); }
.empty-state { text-align: center; padding: 36px 22px 30px; border: 1px solid var(--border);
  background: var(--surface); border-radius: 16px; }
.empty-illustration { position: relative; width: 120px; height: 105px; margin: 0 auto 23px;
  display: grid; place-items: center; }
.empty-illustration::before { content: ""; position: absolute; width: 94px; height: 94px;
  border-radius: 50%; background: var(--surface-tint); }
.empty-tile { position: absolute; width: 67px; height: 76px; border: 1px solid var(--border);
  border-radius: 18px; background: var(--surface-tint); transform: rotate(-13deg); left: 10px; top: 16px; }
.empty-tile.front { left: 41px; top: 12px; transform: rotate(9deg); display: grid; place-items: center;
  background: #fff; box-shadow: 0 8px 15px rgba(34, 37, 45, 0.08); color: var(--primary); }
.empty-tile .icon { width: 32px; height: 32px; transform: rotate(-9deg); }
.empty-state h2 { font-size: 20px; margin-bottom: 10px; }
.empty-state p { max-width: 330px; margin: 0 auto 23px; font-size: 14px; color: var(--muted); line-height: 1.65; }
.empty-state .primary { display: inline-flex; gap: 8px; align-items: center; min-height: 48px; padding: 12px 20px; }
.empty-profile-actions { justify-content: center; gap: 8px; }
.empty-profile-actions > .primary, .empty-profile-actions > .secondary { flex: 0 1 auto; min-height: 44px; padding: 8px 13px; }
.empty, .error { border-radius: 14px; padding: 20px; background: var(--surface-tint); color: var(--muted); font-size: 14px; }
.error { background: var(--danger-bg); color: var(--danger-text); }
.status { padding: 12px 15px; margin: 0 0 18px; border-radius: 12px; font-size: 13px;
  color: var(--primary-soft-text); background: var(--primary-soft); }
.search-field { position: relative; display: flex; align-items: center; margin-bottom: 16px; }
.search-field > .icon { position: absolute; left: 14px; width: 19px; color: var(--muted); }
.search-field input { margin: 0; padding: 12px 14px 12px 43px; border-radius: 14px; background: var(--surface); border-color: var(--border); }
input, textarea { width: 100%; min-width: 0; min-height: 46px; border: 1px solid var(--border);
  border-radius: 12px; padding: 11px 13px; background: var(--surface); color: var(--text); outline: none; font-size: 16px; }
input::placeholder, textarea::placeholder { color: var(--muted); }
input:focus, textarea:focus { border-color: var(--focus); box-shadow: var(--focus-shadow); }
label { display: block; font-size: 14px; font-weight: 500; color: var(--muted); margin: 16px 0 7px; }
input[type="radio"] { width: 17px; min-height: 17px; margin: 0 7px 0 0; accent-color: var(--primary); }
textarea { min-height: 86px; resize: vertical; }
.actions { display: flex; gap: 9px; flex-wrap: wrap; margin-top: 18px; }
.actions label { display: flex; align-items: center; margin: 0; padding: 11px 15px; background: var(--surface-tint); border-radius: 11px; font-size: 14px; }
.actions > .primary { flex-grow: 1; }
.profile-types { border: 0; margin: 0; min-width: 0; padding: 0; }
.profile-types .actions { margin-top: 0; }
.profile-type-legend { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0;
  overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0; }
.profile-member-fields { margin-top: 8px; }
.profile-member-fields .lead { margin: 6px 0 0; }
.invite-links { padding-left: 18px; }
.invite-links li { margin-bottom: 15px; }
.invite-links { list-style: none; padding: 0; margin-bottom: 0; }
.invite-links li:last-child { margin-bottom: 0; }
.invite-row { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 10px; }
.invite-row strong { display: block; font-size: 15px; }
.invite-row .invite-caption { font-size: 12px; color: var(--muted); }
.invite-row button { font-size: 12px; padding: 9px 11px; }
.invite-row code { grid-column: 1 / -1; }
.invite-links code, .group-invite-url { display: block; overflow-wrap: anywhere; font-size: 13px; margin-top: 6px; color: var(--primary-soft-text); }
.group-invite-settings { margin-bottom: 20px; padding-bottom: 18px; border-bottom: 1px solid var(--border); }
.group-invite-copy .actions { margin-top: 8px; }
.tabs { display: flex; gap: 5px; background: var(--surface-tint); border-radius: 12px; padding: 4px; margin: 15px 0; }
.tabs > button { flex: 1; min-width: 0; min-height: 40px; padding: 8px 7px; background: transparent;
  border: 0; border-radius: 9px; color: var(--muted); font-size: 13px; font-weight: 600; }
.tabs > button.tab-active { background: #fff; color: var(--primary-soft-text); box-shadow: 0 2px 5px rgba(34, 37, 45, 0.07); }
.lesson-filters { display: grid;
  grid-template-columns: minmax(max-content, 1fr) minmax(max-content, 1.5fr) minmax(max-content, 1.25fr); }
.lesson-filters > button { display: flex; align-items: center; justify-content: center; gap: 5px;
  min-height: 44px; padding: 5px 7px; white-space: nowrap; }
.lesson-filter-count { min-width: 17px; padding: 1px 4px; border-radius: 6px;
  background: var(--primary-soft); color: var(--primary-soft-text); font-size: 11px; font-variant-numeric: tabular-nums; }
.student-workspace { padding: 20px 16px; }
.student-workspace > h2 { font-size: 22px; }
.student-tab-content { padding-top: 8px; }
.student-tab-content > h2 { font-size: 18px; margin-top: 6px; }
.student-tab-content > .lead { margin-bottom: 10px; }
.back-button { display: inline-flex; align-items: center; gap: 4px; min-height: 42px; border: 0;
  background: transparent; padding: 0 0 15px; color: var(--muted); font-size: 14px; }
.back-button .icon { width: 18px; }
.readonly-line { margin: 8px 0; font-size: 13px; color: var(--muted); }
.card .actions button { font-size: 13px; }
.card-image-area { min-height: 158px; margin-bottom: 16px; display: flex; flex-direction: column; justify-content: center;
  border: 1px solid var(--border); border-radius: 13px; overflow: hidden; background: var(--surface-tint); }
.card-thumbnail { width: 100%; height: 156px; display: block; object-fit: cover; background: var(--surface-tint); }
.image-placeholder { min-height: 130px; display: grid; place-items: center; font-size: 13px; color: var(--muted); }
.image-attribution { min-height: 30px; padding: 8px 10px; font-size: 11px; color: var(--muted); }
.image-attribution a { color: var(--primary-soft-text); }
.image-options { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 10px; }
.image-option { min-width: 0; padding: 6px; background: #fff; text-align: left; }
.image-option img { width: 100%; height: 82px; object-fit: cover; border-radius: 7px; }
.image-option-meta { margin-top: 5px; overflow: hidden; font-size: 11px; color: var(--muted); text-overflow: ellipsis; white-space: nowrap; }
.image-state { margin-top: 9px; padding: 10px; border-radius: 10px; background: var(--primary-soft); color: var(--primary-soft-text); font-size: 13px; }
.bottom-nav { position: fixed; bottom: 0; left: 50%; transform: translateX(-50%); z-index: 20;
  display: flex; width: min(100%, 760px); padding: 10px 16px calc(10px + env(safe-area-inset-bottom));
  border-top: 1px solid var(--border); background: var(--nav-bg); backdrop-filter: blur(16px); }
.bottom-nav button { flex: 1; display: flex; align-items: center; flex-direction: column; gap: 5px;
  border: 0; background: transparent; min-height: 55px; border-radius: 14px; padding: 7px 4px; color: var(--muted); font-size: 11px; font-weight: 600; }
.bottom-nav button.tab-active { color: var(--primary-soft-text); background: var(--primary-soft); }
.bottom-nav button .icon { width: 23px; height: 23px; }
.help-item { display: flex; gap: 14px; margin: 23px 0; }
.help-icon { flex-shrink: 0; width: 38px; height: 38px; display: grid; place-items: center;
  background: var(--primary-soft); color: var(--primary-soft-text); border-radius: 12px; }
.help-item h3 { margin: 0 0 4px; font-size: 15px; }
.help-item p, .help-item ol { color: var(--muted); font-size: 14px; margin: 0; line-height: 1.6; }
.help-item ol { margin: 6px 0 8px; padding-left: 18px; }
.help-item li + li { margin-top: 5px; }
.help-item .help-link { margin-top: 10px; }
.help-link { display: flex; align-items: center; justify-content: center; gap: 8px; min-height: 47px; border-radius: 12px;
  padding: 12px; text-decoration: none; background: var(--primary-soft); color: var(--primary-soft-text); font-size: 14px; font-weight: 600; }
.edvibe-homework-link { width: fit-content; margin: 10px 0 0; }
.review-track {
  display: flex; gap: 12px; overflow-x: auto; scroll-snap-type: x mandatory;
  overscroll-behavior-x: contain; scrollbar-width: none;
}
.review-track::-webkit-scrollbar, .review-dots::-webkit-scrollbar { display: none; }
.review-track .hero-panel { flex: 0 0 100%; min-width: 0; scroll-snap-align: start; display: flex; flex-direction: column; }
.review-track .hero-info { flex: 1 0 auto; }
.review-track .hero-info > div { align-self: start; }
.review-track .hero-action { flex: none; margin-top: auto; }
.review-track .hero-action:active:not(:disabled) { transform: none; }
.review-dots {
  position: relative; display: flex; width: fit-content; max-width: 100%; margin: 3px auto 0;
  overflow-x: auto; scrollbar-width: none;
}
.review-dots button {
  display: grid; place-items: center; flex: 0 0 26px; min-height: 32px;
  background: transparent; padding: 0; border: 0; outline-offset: -3px;
}
.review-dots button::before {
  content: ""; width: 7px; height: 7px; border-radius: 8px; background: var(--action); opacity: .3;
}
.review-dots button[aria-current="true"]::before { width: 18px; opacity: 1; }
.review-carousel + .group-title { margin-top: 6px; }
@media (prefers-reduced-motion: no-preference) {
  .review-track { scroll-behavior: smooth; }
  .review-dots button::before { transition: width .16s, opacity .16s; }
}
.lesson-row .profile-info strong, .lesson-row .profile-info span { display: block; overflow-wrap: anywhere; }
.lesson-row > .badge { flex-shrink: 0; max-width: 46%; }
.lesson-help { margin-bottom: 16px; }
.review-status { margin-top: 12px; color: var(--muted); font-size: 14px; }
.review-status:empty { display: none; }
.review-card-heading h2 { margin: 0; }
.review-card-heading { margin: 0 0 12px; }
.review-card-list { display: grid; gap: 8px; }
.review-card { border: 1px solid var(--border); border-radius: 14px; background: var(--surface); }
.review-card summary { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 12px;
  min-height: 54px; padding: 10px 14px; list-style: none; cursor: pointer; border-radius: inherit; }
.review-card summary::-webkit-details-marker { display: none; }
.review-card summary:focus-visible { outline: 3px solid var(--focus); outline-offset: 2px; }
.review-card summary .icon { width: 18px; color: var(--muted); }
.review-card[open] summary .icon { transform: rotate(90deg); }
.review-card-words { display: grid; gap: 2px; min-width: 0; overflow-wrap: anywhere; }
.review-card-words strong { font: 650 17px/1.3 var(--sans); }
.review-card-words > span { color: var(--muted); font-size: 14px; }
.review-card-editor { margin: 0 14px; padding: 12px 0 14px; border-top: 1px solid var(--border); }
.review-card-editor > label:first-child { margin-top: 0; }
.review-card-editor .actions button { font-size: 13px; }
.lesson-review-toolbar { position: sticky; bottom: calc(76px + env(safe-area-inset-bottom)); z-index: 4;
  margin-top: 12px; padding: 6px 0; background: var(--page-bg); }
.lesson-review-toolbar > .actions { display: grid; grid-template-columns: auto minmax(0, 1fr); margin: 0; }
.lesson-review-toolbar > .actions > :only-child { grid-column: 1 / -1; }
.lesson-review-toolbar > .actions button { padding: 12px 8px; font-size: 15px; min-height: 50px; border: 0; box-shadow: none; }
.lesson-review-toolbar .review-status { margin: 5px 4px 0; }
.lesson-edit-toolbar > .actions { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
#lesson-reviews details.panel:has([data-action="delete-lesson"]) {
  border: 0; border-top: 1px solid var(--border); border-radius: 0; padding: 6px 0 0;
  background: transparent; box-shadow: none; --accent: var(--danger-text);
}
#lesson-reviews details.panel:has([data-action="delete-lesson"]) > summary {
  display: flex; align-items: center; justify-content: center; gap: 8px;
  min-height: 48px; list-style: none; font-size: 15px; font-weight: 600;
}
#lesson-reviews details.panel > summary::-webkit-details-marker { display: none; }
#lesson-reviews details.panel:has([data-action="delete-lesson"]) > summary::before {
  content: ""; width: 19px; height: 19px; background: currentColor;
  --bin: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' stroke='black' fill='none' stroke-width='1.8' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M3 6h18M9 6V3h6v3m-10 0 1 14q0 1 1 1h10q1 0 1-1l1-14m-9 4v7m4-7v7'/%3E%3C/svg%3E");
  -webkit-mask: var(--bin) center / contain no-repeat; mask: var(--bin) center / contain no-repeat;
}
#lesson-reviews details.panel[open] > p { font-size: 14px; line-height: 1.5; }
#lesson-reviews details.panel .actions button { min-height: 46px; font-size: 14px; border: 0; }
#lesson-reviews button[data-action="delete-lesson"] { background: var(--danger-bg); color: var(--danger-text); }
@media (max-width: 360px) {
  .lesson-review-toolbar > .actions button, #lesson-reviews details.panel .actions button { font-size: 14px; padding-inline: 5px; }
}
[data-lesson-demo] .bottom-nav { display: none; }
[data-lesson-demo] .page { padding-bottom: 24px; }
[data-lesson-demo] .lesson-review-toolbar { bottom: 8px; }
.demo-note { margin: 0 0 18px; padding: 10px 12px; border-radius: 12px;
  color: var(--primary-soft-text); background: var(--primary-soft); font-size: 14px; }
.recipient-list, .meeting-list { padding: 0; list-style: none; margin: 0; }
.recipient-list li, .meeting-list li { display: flex; justify-content: space-between; align-items: center; gap: 8px;
  border-bottom: 1px solid var(--border); padding: 9px 0; overflow-wrap: anywhere; }
.recipient-list li:last-child, .meeting-list li:last-child { border-bottom: none; }
.recipient-list .badge { flex-shrink: 0; }
.actions + .delivery-summary { margin-top: 16px; }
.delivery-summary li { flex-wrap: wrap; }
.delivery-summary .delivery-actions { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.delivery-summary .delivery-actions button { min-height: 36px; padding: 6px 10px; }
.published-edvibe .actions { margin-bottom: 0; }
.multiline { white-space: pre-wrap; }
.profile-tabs { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); }
.profile-tabs > button { min-height: 44px; }
.profile-title-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; }
.profile-title-row h2 { min-width: 0; margin: 0; }
:is(.student-workspace, .section-heading) button.group-icon {
  display: inline-grid; place-items: center; flex: 0 0 44px; width: 44px; height: 44px;
  padding: 0; border: 0; border-radius: 12px; color: var(--primary-soft-text); background: transparent;
}
:is(.student-workspace, .section-heading) button.group-icon:is(:hover, :focus-visible, :active, [aria-pressed="true"]) {
  background: var(--primary-soft);
}
.group-overview-section { margin: 0 0 16px; padding: 0 0 16px; border-bottom: 1px solid var(--border); }
.group-overview-section:last-child { margin: 0; padding: 0; border: 0; }
.group-overview-section h3 { margin: 0 0 6px; }
.group-overview-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
.group-overview-heading h3, .group-overview-heading .readonly-line { margin: 0; }
.group-overview-heading > .badge { text-align: center; font-size: 11px; }
.group-overview .group-invite-copy .lead { margin: 0; }
.group-overview .group-invite-copy button { background: var(--primary); color: #fff; }
.group-zoom-details { margin-top: 10px; }
.group-zoom-details > summary { display: inline-flex; align-items: center; min-height: 44px; list-style: none;
  padding: 8px 12px; border-radius: 12px; cursor: pointer; font-size: 14px; font-weight: 600; }
.group-zoom-details > summary::-webkit-details-marker { display: none; }
.group-zoom-details > summary:focus-visible { outline: 3px solid var(--focus); outline-offset: 3px; }
.group-zoom-details .actions > .primary { flex-grow: 0; }
.group-overview .recipient-list { margin-top: 6px; }
.group-participant-name { min-width: 0; font-weight: 600; }
@media (max-width: 440px) {
  .page { padding-inline: 16px; }
  .app-header { gap: 10px; padding-block: 16px 12px; margin-bottom: 16px; }
  .brand-mark { width: 36px; height: 36px; border-radius: 10px; }
  .brand-mark .icon { width: 21px; height: 21px; }
  .brand-name { font-size: 21px; }
  .brand-caption { margin-top: 2px; }
  .section-heading { gap: 8px; margin-bottom: 15px; }
  .section-heading h1 { font-size: 26px; }
  .section-heading p { margin-top: 4px; font-size: 13px; line-height: 1.35; }
  .section-add { gap: 4px; padding: 7px 10px; white-space: nowrap; }
  .section-add .icon { width: 17px; height: 17px; }
  .search-field { margin-bottom: 12px; }
  .search-field input { min-height: 44px; padding-block: 9px; }
  .profile-list { gap: 8px; }
  .profile-card { gap: 10px; padding: 11px 12px; }
  .profile-info h2 { margin-bottom: 2px; line-height: 1.25; }
  .profile-info > span { display: block; line-height: 1.35; }
  .lesson-row .profile-info strong { line-height: 1.3; }
  .profile-avatar { width: 38px; height: 38px; border-radius: 12px; font-size: 15px; }
  .profile-avatar .icon { width: 18px; height: 18px; }
  .lesson-row > .badge { padding: 3px 6px; font-size: 11px; }
  .lesson-filters { margin: 12px 0; }
  .lesson-filters > button { padding-inline: 4px; }
  .profile-tabs { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (min-width: 375px) and (max-width: 440px) {
  .profile-tabs.group-tabs { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .profile-tabs.group-tabs > button { padding-inline: 3px; }
}
@media (min-width: 640px) {
  .app-header { padding-top: 30px; padding-bottom: 18px; }
  .page { padding-left: 28px; padding-right: 28px; }
  .empty-state { padding: 46px 30px; }
  .empty-state h2 { font-size: 23px; }
}
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { scroll-behavior: auto !important; transition: none !important; } }
"""

SCRIPT = """
const tg = window.Telegram && window.Telegram.WebApp;
if (tg) {
  tg.ready();
  tg.expand();
}
const initData = tg?.initData || "";
const demoMode = document.body.hasAttribute("data-lesson-demo");
const statusEl = document.getElementById("status");
const topTabsEl = document.getElementById("top-tabs");
const profilesEl = document.getElementById("profiles");
const detailEl = document.getElementById("profile-detail");
const reviewsEl = document.getElementById("lesson-reviews");

let profiles = [];
let activeMainSection = "profiles";
let selectedProfile = null;
let selectedStudentTab = "cards";
let currentTab = "draft";
let draftCards = [];
let publishedCards = [];
let selectedHomeworkItems = [];
let addFormOpen = false;
let profileFormOpen = false;
let profileFormType = "individual";
let profileDraft = { individual: "", group: "", members: "" };
let profileSearch = "";
let mainRequestVersion = 0;
let createdProfileInvites = [];
let profileRequestVersion = 0;
const vocabularyEdits = new Map();
const imageOptionsState = new Map();
let imageOptionsRequestGeneration = 0;

function setStatus(text) {
  statusEl.textContent = text;
  statusEl.hidden = !text;
}

function headers() {
  return {
    "content-type": "application/json",
    "x-telegram-init-data": initData,
  };
}

function escapeHtml(value) {
  return String(value || "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function setActiveMainSection(section) {
  activeMainSection = section;
  showDashboardSection(section === "help" ? "settings" : section);
  window.scrollTo(0, 0);
  mainRequestVersion += 1;
  profileRequestVersion += 1;
  setStatus("");
  selectedProfile = null;
  cancelAllImageOptionsRequests();
  for (const button of topTabsEl.querySelectorAll("button[data-main-section]")) {
    button.classList.toggle("tab-active", button.dataset.mainSection === section);
    button.setAttribute("aria-current", button.dataset.mainSection === section ? "page" : "false");
  }
  profilesEl.classList.toggle("hidden", section !== "profiles");
  detailEl.classList.add("hidden");
  reviewsEl.classList.toggle("hidden", section !== "reviews");
}

function renderHelp() {
  setActiveMainSection("help");
  reviewsEl.classList.remove("hidden");
  reviewsEl.innerHTML = sectionHeading("Помощь", "Как устроена работа в TutorHelper") + `
    <section class="panel">
      <div class="help-item"><span class="help-icon">${icon("users")}</span><div><h3>Добавьте ученика или группу</h3>
        <p>Откройте раздел «Ученики» и нажмите «Добавить». У группы есть общая ссылка для всех учеников.</p></div></div>
      <div class="help-item"><span class="help-icon">${icon("book")}</span><div><h3>Подключите уроки</h3>
        <p>Откройте ученика или группу и подключите аккаунт ведущего. В разделе Zoom выберите сохранённую встречу или вставьте ссылку на новую.</p></div></div>
      <div class="help-item"><span class="help-icon">${icon("book")}</span>
        <div>${document.getElementById("zoom-recording-help").innerHTML}</div></div>
      <div class="help-item"><span class="help-icon">${icon("check")}</span><div><h3>Проверьте и отправьте</h3>
        <p>После занятия откройте нужный разбор в разделе «Уроки». Проверьте домашку и слова перед отправкой.</p></div></div>
      <a class="help-link" href="https://t.me/EnglishTutorHelperAIBot" target="_blank" rel="noopener noreferrer">Открыть Telegram-бота</a>
    </section>`;
}

function safeHttpsUrl(value) {
  try {
    const parsed = new URL(String(value || ""));
    return parsed.protocol === "https:" ? parsed.href : "";
  } catch (_) {
    return "";
  }
}

function edvibeHomeworkLink(value) {
  const url = safeHttpsUrl(value);
  return url ? `<a class="help-link edvibe-homework-link" href="${escapeHtml(url)}" target="_blank"
    rel="noopener noreferrer">Открыть задание в Edvibe</a>` : "";
}

async function api(path, options = {}) {
  if (demoMode) return demoLessonApi(path, options);
  const response = await fetch(path, {
    ...options,
    headers: { ...headers(), ...(options.headers || {}) },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const unavailable = response.status === 401 || response.status === 403;
    throw new Error(unavailable ? "Откройте кабинет заново через Telegram."
      : typeof body.detail === "string" ? body.detail : "Не удалось выполнить действие. Попробуйте ещё раз.");
  }
  if (response.status === 204) return {};
  return response.json();
}


function icon(name) {
  const paths = {
    users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    book: '<path d="M12 5c-3-2-6-2-9-1v15c3-1 6-1 9 1 3-2 6-2 9-1V4c-3-1-6-1-9 1Z"/><path d="M12 5v15"/>',
    check: '<path d="m8 12 3 3 5-6"/><path d="M9 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2h-4"/><path d="M9 2h6v4H9z"/>',
    help: '<circle cx="12" cy="12" r="9"/><path d="M9.8 9a2.3 2.3 0 0 1 4.4 1c0 1.5-2.2 1.8-2.2 3.3M12 17h.01"/>',
    settings: '<path d="M10 2h4l.5 2.4 2 .8 2.1-1.3 2.8 2.8-1.3 2.1.8 2 2.4.5v4l-2.4.5-.8 2 1.3 2.1-2.8 2.8-2.1-1.3-2 .8-.5 2.4h-4l-.5-2.4-2-.8-2.1 1.3-2.8-2.8 1.3-2.1-.8-2-2.4-.5v-4l2.4-.5.8-2-1.3-2.1 2.8-2.8 2.1 1.3 2-.8Z" transform="translate(1.44 .3) scale(.88)"/><circle cx="12" cy="12" r="3.5"/>',
    refresh: '<path stroke-width="1.6" d="M19 9a7.5 7.5 0 1 0 .2 5M19 4.5V9h-4.5"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 4 4"/>',
    chevron: '<path d="m9 5 7 7-7 7"/>',
    back: '<path d="m15 5-7 7 7 7"/>',
  };
  return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${paths[name] || paths.book}</svg>`;
}

function sectionHeading(title, subtitle, action = "") {
  return `<header class="section-heading"><div><h1>${title}</h1>${subtitle ? `<p>${subtitle}</p>` : ""}</div>${action}</header>`;
}

function emptyState(title, text, action = "", symbol = "users") {
  return `<section class="empty-state"><div class="empty-illustration" aria-hidden="true">
    <span class="empty-tile"></span><span class="empty-tile front">${icon(symbol)}</span></div>
    <h2>${title}</h2><p>${text}</p>${action}</section>`;
}

function profileTypeLabel(profile) {
  return profile.profile_type === "group" ? "Группа" : "Ученик";
}

function profileTemplate(profile) {
  const name = profile.name.replace(/^демо\\s*·\\s*/iu, "").replace(/\\s+[ABC][12]\\+?$/iu, "");
  const words = name.normalize("NFC").match(/\\p{L}[\\p{L}\\p{M}]*/gu) ?? [];
  const initials = words.slice(0, 2).map(([initial]) => initial).join("").toUpperCase();
  return `<button type="button" class="profile-card" data-profile-id="${profile.id}" aria-label="Открыть профиль ${escapeHtml(profile.name)}">
      <span class="profile-avatar" aria-hidden="true">${initials ? escapeHtml(initials) : icon("users")}</span>
      <span class="profile-info"><h2>${escapeHtml(profile.name)}</h2>
      <span>${profileTypeLabel(profile)}</span></span>${icon("chevron")}
    </button>`;
}

function groupInviteCopyTemplate(link, action) {
  return `<div class="group-invite-copy">
    <p class="lead">Отправьте ссылку в общий чат группы.</p>
    <div class="actions"><button type="button" class="secondary" data-action="${action}">Скопировать приглашение</button></div>
    <code class="group-invite-url" data-group-invite-url hidden>${escapeHtml(link)}</code>
  </div>`;
}

async function copyGroupInvite(button, link) {
  try {
    await navigator.clipboard.writeText(link);
    button.textContent = "Скопировано";
  } catch {
    const code = button.closest(".group-invite-copy")?.querySelector("[data-group-invite-url]");
    if (code) code.hidden = false;
  }
}

function profileInviteLinksTemplate() {
  if (!createdProfileInvites.length) return "";
  const rows = createdProfileInvites.map((student, index) => `
    <li class="invite-row"><div><strong>${escapeHtml(student.name)}</strong><span class="invite-caption">Личная ссылка</span></div>
      <button type="button" class="secondary" data-action="copy-invite" data-invite-index="${index}"
        aria-label="Скопировать ссылку для ${escapeHtml(student.name)}">Копировать</button>
      <code hidden data-invite-fallback>${escapeHtml(student.invite_link)}</code></li>`).join("");
  return `
    <section class="panel">
      <h2>Ссылки для учеников</h2>
      <p class="lead">Отправьте каждому ученику его ссылку.</p>
      <ul class="invite-links">${rows}</ul>
    </section>`;
}

function profileCreateFormTemplate() {
  const isGroup = profileFormType === "group";
  const individualChecked = isGroup ? "" : "checked";
  const groupChecked = isGroup ? "checked" : "";
  const memberFieldsClass = isGroup ? "" : "hidden";
  const nameLabel = isGroup ? "Название группы" : "Имя ученика";
  const namePlaceholder = isGroup ? "Например, Speaking B1" : "Например, Анна";
  if (!profileFormOpen) return "";
  return `
    <section class="panel" id="profile-create-form">
      <h2>Добавить ученика или группу</h2>
      <fieldset class="profile-types">
        <legend class="profile-type-legend">Тип профиля</legend>
        <div class="actions">
          <label><input type="radio" name="profile_type" value="individual" ${individualChecked}> Ученик</label>
          <label><input type="radio" name="profile_type" value="group" ${groupChecked}> Группа</label>
        </div>
      </fieldset>
      <label for="profile-name">${nameLabel}</label>
      <input id="profile-name" name="profile_name" value="${escapeHtml(profileDraft[profileFormType])}" placeholder="${namePlaceholder}">
      <div class="profile-member-fields ${memberFieldsClass}">
        <label for="profile-members">Ученики в группе (необязательно)</label>
        <textarea id="profile-members" name="member_names" placeholder="Анна, Мария, Катя" aria-describedby="profile-members-help">${escapeHtml(profileDraft.members)}</textarea>
        <p id="profile-members-help" class="lead">Список можно оставить пустым. Ученики появятся после входа по общей ссылке.</p>
      </div>
      <div class="actions">
        <button type="button" class="primary" data-action="create-profile">Создать</button>
        <button type="button" class="secondary" data-action="hide-profile-form">Отмена</button>
      </div>
    </section>`;
}

function renderProfiles() {
  reviewsEl.classList.add("hidden");
  detailEl.classList.add("hidden");
  profilesEl.classList.remove("hidden");
  const addButton = profiles.length && !profileFormOpen
    ? `<button type="button" class="group-icon" data-action="show-profile-form"
        aria-label="Добавить ученика или группу" title="Добавить ученика или группу">${icon("plus")}</button>` : "";
  const heading = sectionHeading("Ученики", "Карточки и задания", addButton);
  const search = profiles.length && !profileFormOpen
    ? `<div class="search-field">${icon("search")}<input type="search" name="profile_search"
        aria-label="Найти ученика или группу" placeholder="Найти ученика или группу" value="${escapeHtml(profileSearch)}"></div>` : "";
  const list = profileFormOpen ? "" : profiles.length ? `<div class="profile-list" id="profile-list">${filteredProfilesTemplate()}</div>`
    : emptyState("Начните с ученика или группы",
      "Пригласите учеников в Telegram и привяжите встречу для разбора урока.",
      `<div class="actions empty-profile-actions">
        <button type="button" class="primary" data-action="show-profile-form" data-profile-type="group">Создать группу</button>
        <button type="button" class="secondary" data-action="show-profile-form" data-profile-type="individual">Добавить ученика</button>
      </div>`);
  profilesEl.innerHTML = `${heading}${profileCreateFormTemplate()}${profileInviteLinksTemplate()}${search}${list}`;
}

function filteredProfilesTemplate() {
  const matches = profiles.filter((profile) => profile.name.toLocaleLowerCase("ru").includes(profileSearch.toLocaleLowerCase("ru")));
  return matches.length ? matches.map(profileTemplate).join("") : '<div class="empty">Никого не нашли. Попробуйте другое имя.</div>';
}

function reviewCardTemplate(card) {
  return `
    <details class="review-card" name="lesson-vocabulary" data-review-card-id="${card.id}">
      <summary>
        <span class="review-card-words">
          <strong lang="en" data-review-card-term>${escapeHtml(card.term)}</strong>
          <span data-review-card-translation>${escapeHtml(card.translation_ru)}</span>
        </span>
        ${icon("chevron")}
      </summary>
      <div class="review-card-editor">
        ${cardImageTemplate(card)}
        <label for="review-term-${card.id}">Слово / фраза</label>
        <input id="review-term-${card.id}" name="term" lang="en" value="${escapeHtml(card.term)}">
        <label for="review-translation-${card.id}">Перевод</label>
        <input id="review-translation-${card.id}" name="translation_ru" value="${escapeHtml(card.translation_ru)}">
        <label for="review-example-${card.id}">Пример</label>
        <textarea id="review-example-${card.id}" name="example_sentence" lang="en">${escapeHtml(card.example_sentence || "")}</textarea>
        <div class="actions">
          <button type="button" class="danger" data-action="delete-review-card">Удалить карточку</button>
        </div>
      </div>
    </details>`;
}

async function loadProfiles() {
  if (!initData) {
    profilesEl.innerHTML = '<div class="error">Откройте эту страницу внутри Telegram WebApp.</div>';
    setStatus("Откройте кабинет через кнопку в Telegram-боте");
    return;
  }
  const requestVersion = mainRequestVersion;
  setStatus("Загружаю учеников...");
  try {
    const data = await api("/api/teacher/card-profiles");
    profiles = data.profiles || [];
    if (requestVersion !== mainRequestVersion) return;
    renderProfiles();
    setStatus("");
  } catch (error) {
    profilesEl.innerHTML = `<div class="error">Ошибка загрузки: ${escapeHtml(error.message)}</div>`;
    setStatus("Ошибка");
  }
}

function parseMemberNames(value) {
  const names = [];
  const seen = new Set();
  for (const rawName of String(value || "").split(",")) {
    const name = rawName.trim();
    if (name && !seen.has(name)) {
      names.push(name);
      seen.add(name);
    }
  }
  return names;
}

async function createLearningProfile(button) {
  const form = button.closest("#profile-create-form");
  const profileType = form.querySelector('[name="profile_type"]:checked').value;
  const name = form.querySelector('[name="profile_name"]').value.trim();
  const isGroup = profileType === "group";
  const memberNames = isGroup ? parseMemberNames(form.querySelector('[name="member_names"]').value) : [];
  if (!name) {
    setStatus(isGroup ? "Введите название группы" : "Введите имя ученика");
    return;
  }
  const request = mainRequestVersion;
  const controls = form.querySelectorAll("input, textarea, button");
  const isCurrentForm = () => request === mainRequestVersion && form.isConnected
    && !profilesEl.classList.contains("hidden");
  controls.forEach(control => { control.disabled = true; });
  try {
    const result = await api("/api/teacher/card-profiles", {
      method: "POST",
      body: JSON.stringify({ profile_type: profileType, name, member_names: memberNames }),
    });
    profiles = [...profiles.filter(profile => profile.id !== result.profile.id), result.profile];
    if (!isCurrentForm()) return;
    profileSearch = "";
    profileFormOpen = false;
    createdProfileInvites = isGroup ? [] : result.students || [];
    if (isGroup) {
      await openProfile(result.profile.id);
    } else {
      renderProfiles();
      setStatus("Ученик создан");
    }
  } catch (error) {
    if (isCurrentForm()) setStatus(`Ошибка: ${error.message}`);
  } finally {
    controls.forEach(control => { control.disabled = false; });
  }
}

async function openProfile(profileId, tab = null) {
  cancelAllImageOptionsRequests();
  selectedProfile = profiles.find((profile) => profile.id === Number(profileId));
  if (!selectedProfile) return;
  currentTab = "draft";
  addFormOpen = false;
  selectedStudentTab = tab ?? (selectedProfile.profile_type === "group" ? "overview" : "cards");
  selectedHomeworkItems = [];
  profileRequestVersion += 1;
  profilesEl.classList.add("hidden");
  detailEl.classList.remove("hidden");
  await loadProfileTab();
}

async function loadProfileCards() {
  if (!selectedProfile) return;
  const request = profileRequestVersion;
  const query = `profile_id=${selectedProfile.id}`;
  const [draftData, publishedData] = await Promise.all([
    api(`/api/teacher/cards?${query}&status=draft`),
    api(`/api/teacher/cards?${query}&status=published`),
  ]);
  if (request !== profileRequestVersion) return;
  draftCards = (draftData.cards || []).map(card => ({ ...card, ...vocabularyEdits.get(card.id)?.data }));
  publishedCards = publishedData.cards || [];
  cancelAllImageOptionsRequests();
  renderSelectedProfile();
  setStatus("");
}

async function loadSelectedHomework() {
  if (!selectedProfile) return;
  const request = profileRequestVersion;
  const data = await api(`/api/teacher/homework?profile_id=${selectedProfile.id}`);
  if (request !== profileRequestVersion) return;
  selectedHomeworkItems = data.items || [];
  renderSelectedProfile();
}

function imageAttributionTemplate(card) {
  const sourceUrl = safeHttpsUrl(card.image_source_url);
  const licenseUrl = safeHttpsUrl(card.image_license_url);
  const creator = card.image_creator ? `${escapeHtml(card.image_creator)} · ` : "";
  const source = sourceUrl
    ? `<a href="${escapeHtml(sourceUrl)}" target="_blank" rel="noopener noreferrer">источник</a>`
    : "источник";
  const licenseText = escapeHtml(card.image_license || "лицензия");
  const license = licenseUrl
    ? `<a href="${escapeHtml(licenseUrl)}" target="_blank" rel="noopener noreferrer">${licenseText}</a>`
    : licenseText;
  return `<div class="image-attribution">Фото: ${creator}${source} · ${license}</div>`;
}

function cardImageTemplate(card) {
  const imageUrl = safeHttpsUrl(card.image_url);
  if (!imageUrl) {
    return '<div class="card-image-area"><div class="image-placeholder">Картинка не выбрана</div></div>';
  }
  return `<div class="card-image-area">
    <img class="card-thumbnail" data-safe-image src="${escapeHtml(imageUrl)}" alt="" loading="lazy">
    ${imageAttributionTemplate(card)}
  </div>`;
}

function hideBrokenImageRegion(image) {
  image.removeAttribute("src");
  const area = image.closest(".card-image-area");
  if (area) area.hidden = true;
}

function imageOptionsTemplate(card) {
  const state = imageOptionsState.get(card.id);
  if (!state?.open) return "";
  if (state.loading && !state.options.length) return '<div class="image-state">Загружаю варианты...</div>';
  if (state.error) return `<div class="error">${escapeHtml(state.error)}</div>`;
  if (state.empty) return '<div class="image-state">Подходящих картинок не найдено.</div>';
  const options = state.options.map((option) => {
    const imageUrl = safeHttpsUrl(option.image_url);
    if (!imageUrl) return "";
    const creator = option.creator ? escapeHtml(option.creator) : "Без автора";
    return `<button type="button" class="image-option" data-action="select-image"
      ${state.loading ? "disabled" : ""} data-image-id="${escapeHtml(option.image_id)}">
      <img data-safe-image src="${escapeHtml(imageUrl)}" alt="">
      <div class="image-option-meta">${creator} · ${escapeHtml(option.license)}</div>
    </button>`;
  }).join("");
  const moreButton = state.hasMore
    ? `<button type="button" class="secondary" data-action="more-images" ${state.loading ? "disabled" : ""}>
        Показать ещё
      </button>`
    : "";
  return `<div class="image-options">${options}</div><div class="actions">${moreButton}</div>`;
}

function editableCardTemplate(card) {
  const imageState = imageOptionsState.get(card.id);
  const imageBusy = Boolean(imageState?.loading);
  return `
    <article class="card" data-card-id="${card.id}">
      ${cardImageTemplate(card)}
      <label>Слово / фраза</label>
      <input name="term" value="${escapeHtml(card.term)}">
      <label>Перевод</label>
      <input name="translation_ru" value="${escapeHtml(card.translation_ru)}">
      <label>Пример</label>
      <textarea name="example_sentence">${escapeHtml(card.example_sentence)}</textarea>
      <p class="review-status" data-card-save-status role="status">${escapeHtml(vocabularyEdits.get(card.id)?.notice)}</p>
      <div class="actions">
        <button type="button" class="secondary" data-action="toggle-images" ${imageBusy ? "disabled" : ""}>
          ${imageState?.open ? "Скрыть варианты" : "Заменить картинку"}
        </button>
        <button type="button" class="ghost" data-action="remove-image"
          ${card.image_url && !imageBusy ? "" : "disabled"}>
          Убрать картинку
        </button>
        <button type="button" class="danger" data-action="delete-card">Удалить</button>
      </div>
      ${imageOptionsTemplate(card)}
    </article>`;
}

function publishedCardTemplate(card) {
  return `
    <article class="card">
      ${cardImageTemplate(card)}
      <h3>${escapeHtml(card.term)} — ${escapeHtml(card.translation_ru)}</h3>
      ${card.example_sentence ? `<p class="readonly-line">${escapeHtml(card.example_sentence)}</p>` : ""}
      <span class="badge badge-muted">Опубликовано</span>
    </article>`;
}

function addWordPanel() {
  return `
    <section class="panel" id="add-word-panel">
      <h3>+ Добавить слово</h3>
      <p class="lead">Добавленное слово появится в конце списка новых карточек.</p>
      <label>Слово / фраза *</label>
      <input name="new_term" placeholder="journey" data-required-manual-card>
      <label>Перевод *</label>
      <input name="new_translation_ru" placeholder="путешествие" data-required-manual-card>
      <label>Пример (необязательно)</label>
      <textarea name="new_example_sentence"></textarea>
      <div class="actions">
        <button type="button" class="secondary" data-action="create-card" disabled>Добавить в список</button>
        <button type="button" class="ghost" data-action="hide-add-form">Отмена</button>
      </div>
    </section>`;
}

function addWordCollapsedButton() {
  return `
    <div class="actions">
      <button type="button" class="secondary" data-action="show-add-form">+ Добавить слово</button>
    </div>`;
}

function payloadFromCard(cardEl) {
  const current = draftCards.find((card) => card.id === Number(cardEl.dataset.cardId));
  return {
    term: cardEl.querySelector('[name="term"]').value,
    translation_ru: cardEl.querySelector('[name="translation_ru"]').value,
    definition_en: current?.definition_en || "",
    example_sentence: cardEl.querySelector('[name="example_sentence"]').value,
    source_phrase: current?.source_phrase || "",
    level: current?.level || "",
  };
}

function manualPayload() {
  return {
    learning_profile_id: selectedProfile.id,
    term: detailEl.querySelector('[name="new_term"]').value,
    translation_ru: detailEl.querySelector('[name="new_translation_ru"]').value,
    definition_en: "",
    example_sentence: detailEl.querySelector('[name="new_example_sentence"]').value,
    source_phrase: "",
    level: "",
  };
}

function updateCreateCardButton() {
  const button = detailEl.querySelector('button[data-action="create-card"]');
  if (!button) return;
  const term = detailEl.querySelector('[name="new_term"]')?.value.trim() || "";
  const translation = detailEl.querySelector('[name="new_translation_ru"]')?.value.trim() || "";
  button.disabled = !term || !translation;
}

function studentTabClass(tab) {
  return selectedStudentTab === tab ? "tab-active" : "secondary";
}

function homeworkBlockTemplate(item) {
  const title = item.slot === "current" ? "Текущее ДЗ" : "Предыдущее ДЗ";
  const edvibeLink = edvibeHomeworkLink(item.edvibe_url);
  const homework = (item.homework_items || []).length
    ? `<ul>${item.homework_items.map((homeworkItem) => `<li>${escapeHtml(homeworkItem)}</li>`).join("")}</ul>`
    : edvibeLink ? "" : '<p class="readonly-line">Домашка не указана.</p>';
  return `
    <article class="card">
      <h3>${title}</h3>
      <p class="readonly-line">${escapeHtml(item.lesson_date_label)}</p>
      ${item.summary_text ? `<p><strong>Тема</strong><br>${escapeHtml(item.summary_text)}</p>` : ""}
      ${item.wins_text ? `<p class="multiline"><strong>Что получилось</strong><br>${escapeHtml(item.wins_text)}</p>` : ""}
      ${item.focus_text ? `<p class="multiline"><strong>Что повторить</strong><br>${escapeHtml(item.focus_text)}</p>` : ""}
      <h3>📝 Домашка</h3>
      ${homework}${edvibeLink}
      <span class="badge badge-new">${Number(item.new_cards_count || 0)} новых слов</span>
    </article>`;
}

function renderHomeworkTab() {
  const homeworkHtml = selectedHomeworkItems.length
    ? selectedHomeworkItems.map(homeworkBlockTemplate).join("")
    : '<div class="empty">У этого ученика пока нет отправленной домашки.</div>';
  return `<div class="student-tab-content"><h2>Домашка</h2>${homeworkHtml}</div>`;
}

function renderLessonsTab() {
  return `
    <div class="student-tab-content">
      <h2>Уроки</h2>
      ${lessonListTemplate(profileLessons)}
    </div>`;
}

function renderCardsTab() {
  const isNewTab = currentTab === "draft";
  const cards = isNewTab ? draftCards : publishedCards;
  const emptyText = isNewTab ? "Новых карточек пока нет." : "Опубликованных карточек пока нет.";
  const cardHtml = cards.length
    ? cards.map(isNewTab ? editableCardTemplate : publishedCardTemplate).join("")
    : `<div class="empty">${emptyText}</div>`;
  const publishButton = isNewTab && draftCards.length
    ? `<button type="button" class="primary" data-action="publish-all">
        Опубликовать все карточки
      </button>`
    : "";
  const addWordHtml = isNewTab ? (addFormOpen ? addWordPanel() : addWordCollapsedButton()) : "";
  const draftTabClass = isNewTab ? "tab-active" : "secondary";
  const publishedTabClass = !isNewTab ? "tab-active" : "secondary";

  return `
    <div class="student-tab-content">
      <h2>Словарь</h2>
      <p class="lead">${isNewTab ? "Проверьте слова перед публикацией." : "Эти слова уже доступны ученику."}</p>
      <div class="tabs">
        <button type="button" class="${draftTabClass}" data-action="tab-draft">Новые карточки${draftCards.length ? ` · ${draftCards.length}` : ""}</button>
        <button type="button" class="${publishedTabClass}" data-action="tab-published">Опубликованные${publishedCards.length ? ` · ${publishedCards.length}` : ""}</button>
      </div>
      <div id="profile-cards">${cardHtml}</div>
      ${addWordHtml}
      <div class="actions">${publishButton}</div>
    </div>`;
}

function renderSelectedProfile(message = "") {
  if (!selectedProfile) return;
  const content = message || {
    overview: renderGroupOverview, cards: renderCardsTab, homework: renderHomeworkTab,
    lessons: renderLessonsTab, settings: renderProfileSettings,
  }[selectedStudentTab]();
  const isGroup = selectedProfile.profile_type === "group";
  const settingsButton = `<button type="button" data-student-tab="settings"
    class="${isGroup ? 'group-icon' : studentTabClass("settings")}"
    aria-label="Настройки" title="Настройки" aria-pressed="${selectedStudentTab === "settings"}">
    ${isGroup ? icon("settings") : "Настройки"}</button>`;
  detailEl.innerHTML = `
    <button type="button" class="back-button" data-action="back-to-profiles">${icon("back")} Все ученики</button>
    <section class="panel student-workspace">
      <div class="profile-title-row"><h2>${escapeHtml(selectedProfile.name)}</h2>${isGroup ? settingsButton : ""}</div>
      <div class="tabs profile-tabs${isGroup ? ' group-tabs' : ''}" aria-label="${isGroup ? 'Разделы группы' : 'Разделы ученика'}">
        ${isGroup ? `<button type="button" class="${studentTabClass("overview")}" data-student-tab="overview">Обзор</button>` : ""}
        <button type="button" class="${studentTabClass("cards")}" data-student-tab="cards">Карточки</button>
        <button type="button" class="${studentTabClass("homework")}" data-student-tab="homework">Домашка</button>
        <button type="button" class="${studentTabClass("lessons")}" data-student-tab="lessons">Уроки</button>
        ${isGroup ? "" : settingsButton}
      </div>
      ${content}
    </section>`;
  setupPickers(detailEl);
}

async function saveAllDraftCardEdits() {
  await Promise.all(draftCards.map(card => saveVocabularyEdit(card.id)));
}

async function refreshProfilesAndSelectedCardCounts() {
  const data = await api("/api/teacher/card-profiles");
  profiles = data.profiles || [];
  if (selectedProfile) {
    selectedProfile = profiles.find((profile) => profile.id === selectedProfile.id) || selectedProfile;
  }
}

async function publishAllDraftCards(button) {
  if (!selectedProfile || !draftCards.length) return;
  const profileId = selectedProfile.id;
  const request = profileRequestVersion;
  button.disabled = true;
  try {
    await saveAllDraftCardEdits();
    const result = await api("/api/teacher/cards/publish-batch", {
      method: "POST",
      body: JSON.stringify({ learning_profile_id: profileId }),
    });
    if (request !== profileRequestVersion) return;
    await refreshProfilesAndSelectedCardCounts();
    await loadProfileCards();
    setStatus(`Опубликовано: ${result.published_count}`);
  } catch (error) {
    setStatus(`Ошибка: ${error.message}`);
  } finally {
    button.disabled = false;
  }
}

async function deleteCard(cardId) {
  if (!confirm("Удалить эту карточку?")) return;
  const request = profileRequestVersion;
  const edits = vocabularyEdits.get(Number(cardId));
  if (edits) {
    clearTimeout(edits.timer);
    if (edits.pending) await edits.pending.catch(() => {});
  }
  await api(`/api/teacher/cards/${cardId}`, { method: "DELETE" });
  vocabularyEdits.delete(Number(cardId));
  updateClosingConfirmation();
  if (request !== profileRequestVersion) return;
  await refreshProfilesAndSelectedCardCounts();
  await loadProfileCards();
  setStatus("Карточка удалена");
}

async function createManualCard() {
  const payload = manualPayload();
  if (!payload.term.trim() || !payload.translation_ru.trim()) {
    setStatus("Заполните слово и перевод");
    return;
  }
  const createdCard = await api("/api/teacher/cards", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  await refreshProfilesAndSelectedCardCounts();
  draftCards.push(createdCard);
  addFormOpen = false;
  renderSelectedProfile();
  setStatus("Слово добавлено в новые карточки");
}

function syncDraftEditsFromDom() {
  for (const cardEl of detailEl.querySelectorAll("[data-card-id]")) {
    const cardId = Number(cardEl.dataset.cardId);
    const index = draftCards.findIndex((card) => card.id === cardId);
    if (index >= 0) draftCards[index] = { ...draftCards[index], ...payloadFromCard(cardEl) };
  }
}

function replaceDraftCard(updatedCard) {
  syncDraftEditsFromDom();
  const current = draftCards.find((card) => card.id === updatedCard.id);
  const editableFields = ["term", "translation_ru", "definition_en", "example_sentence", "source_phrase", "level"];
  const edits = current ? Object.fromEntries(editableFields.map((field) => [field, current[field]])) : {};
  draftCards = draftCards.map((card) => card.id === updatedCard.id ? { ...updatedCard, ...edits } : card);
  renderSelectedProfile();
}

function imageOptionsRequestOffset(state, nextPage) {
  if (!nextPage) return 0;
  const offset = Number(state?.nextOffset);
  return Number.isFinite(offset) && offset <= 300 ? offset : null;
}

function imageOptionsPage(previous, data, offset) {
  const options = Array.isArray(data.options) ? data.options.slice(0, 3) : [];
  const nextOffset = Number(data.next_offset || offset + 3);
  return {
    ...previous,
    options,
    nextOffset,
    hasMore: options.length === 3 && nextOffset <= 300,
    empty: options.length === 0,
  };
}

function imageOptionsLoadingState(previous) {
  return {
    ...previous,
    open: true,
    loading: true,
    error: "",
    empty: false,
  };
}

function beginImageOptionsRequest(cardId) {
  const previous = imageOptionsState.get(cardId) || {};
  if (previous.controller) previous.controller.abort();
  const request = { token: ++imageOptionsRequestGeneration, controller: new AbortController() };
  imageOptionsState.set(cardId, { ...previous, requestToken: request.token, controller: request.controller });
  return request;
}

function isCurrentImageOptionsRequest(cardId, token) {
  return imageOptionsState.get(cardId)?.requestToken === token;
}

function cancelImageOptionsRequest(cardId) {
  const state = imageOptionsState.get(cardId);
  if (state?.controller) state.controller.abort();
  imageOptionsRequestGeneration += 1;
  imageOptionsState.delete(cardId);
}

function cancelAllImageOptionsRequests() {
  for (const cardId of imageOptionsState.keys()) cancelImageOptionsRequest(cardId);
  imageOptionsState.clear();
}

async function loadImageOptions(cardId, nextPage = false) {
  const previous = imageOptionsState.get(cardId) || { open: true, options: [], nextOffset: 0 };
  const offset = imageOptionsRequestOffset(previous, nextPage);
  if (offset === null) return;
  syncDraftEditsFromDom();
  const request = beginImageOptionsRequest(cardId);
  const state = imageOptionsLoadingState({
    ...previous,
    requestToken: request.token,
    controller: request.controller,
  });
  imageOptionsState.set(cardId, state);
  renderSelectedProfile();
  try {
    const data = await api(`/api/teacher/cards/${cardId}/image-options?offset=${offset}`, {
      signal: request.controller.signal,
    });
    if (!isCurrentImageOptionsRequest(cardId, request.token)) return;
    Object.assign(state, imageOptionsPage(state, data, offset));
  } catch (_) {
    if (!isCurrentImageOptionsRequest(cardId, request.token)) return;
    state.error = "Не удалось загрузить картинки. Попробуйте ещё раз.";
  } finally {
    if (!isCurrentImageOptionsRequest(cardId, request.token)) return;
    syncDraftEditsFromDom();
    state.loading = false;
    delete state.controller;
    imageOptionsState.set(cardId, state);
    renderSelectedProfile();
  }
}

async function toggleImageOptions(cardId) {
  syncDraftEditsFromDom();
  const state = imageOptionsState.get(cardId);
  if (state?.open) {
    if (state.controller) state.controller.abort();
    imageOptionsRequestGeneration += 1;
    state.open = false;
    state.loading = false;
    delete state.controller;
    delete state.requestToken;
    renderSelectedProfile();
    return;
  }
  if (state?.error) {
    await loadImageOptions(cardId);
    return;
  }
  if (state?.options.length) {
    state.open = true;
    imageOptionsState.set(cardId, state);
    renderSelectedProfile();
    return;
  }
  await loadImageOptions(cardId);
}

async function selectCardImage(cardId, imageId) {
  const state = imageOptionsState.get(cardId);
  const option = state?.options.find((candidate) => candidate.image_id === imageId);
  if (!option) return;
  cancelImageOptionsRequest(cardId);
  const busyState = imageOptionsLoadingState({ ...state, controller: null, requestToken: null });
  imageOptionsState.set(cardId, busyState);
  renderSelectedProfile();
  try {
    const updatedCard = await api(`/api/teacher/cards/${cardId}/image`, {
      method: "PUT",
      body: JSON.stringify({ image_id: option.image_id }),
    });
    imageOptionsState.delete(cardId);
    replaceDraftCard(updatedCard);
    setStatus("Картинка выбрана");
  } catch (error) {
    busyState.loading = false;
    busyState.error = "Не удалось выбрать картинку. Попробуйте ещё раз.";
    imageOptionsState.set(cardId, busyState);
    renderSelectedProfile();
    setStatus(`Ошибка: ${error.message}`);
  }
}

async function removeCardImage(cardId) {
  const previous = imageOptionsState.get(cardId) || { open: false, options: [] };
  cancelImageOptionsRequest(cardId);
  const busyState = imageOptionsLoadingState({ ...previous, open: previous.open || false });
  imageOptionsState.set(cardId, busyState);
  renderSelectedProfile();
  try {
    const updatedCard = await api(`/api/teacher/cards/${cardId}/image`, { method: "DELETE" });
    imageOptionsState.delete(cardId);
    replaceDraftCard(updatedCard);
    setStatus("Картинка убрана");
  } catch (error) {
    busyState.loading = false;
    busyState.open = previous.open || false;
    imageOptionsState.set(cardId, busyState);
    renderSelectedProfile();
    setStatus(`Ошибка: ${error.message}`);
  }
}

profilesEl.addEventListener("click", async (event) => {
  const actionButton = event.target.closest("button[data-action]");
  if (actionButton) {
    event.preventDefault();
    try {
      if (actionButton.dataset.action === "show-profile-form") {
        profileFormOpen = true;
        profileFormType = actionButton.dataset.profileType === "group" ? "group" : "individual";
        profileDraft = { individual: "", group: "", members: "" };
        createdProfileInvites = [];
        renderProfiles();
        profilesEl.querySelector('[name="profile_name"]')?.focus();
      }
      if (actionButton.dataset.action === "hide-profile-form") {
        profileFormOpen = false;
        renderProfiles();
      }
      if (actionButton.dataset.action === "create-profile") {
        await createLearningProfile(actionButton);
      }
      if (actionButton.dataset.action === "copy-invite") {
        const student = createdProfileInvites[Number(actionButton.dataset.inviteIndex)];
        if (!student) return;
        try {
          await navigator.clipboard.writeText(student.invite_link);
          actionButton.textContent = "Скопировано";
          setStatus("Ссылка скопирована. Отправьте её ученику в Telegram.");
        } catch (_) {
          actionButton.closest("li").querySelector("[data-invite-fallback]").hidden = false;
          setStatus("Выделите и скопируйте ссылку под именем ученика.");
        }
      }
    } catch (error) {
      setStatus(`Ошибка: ${error.message}`);
    }
    return;
  }
  const profileButton = event.target.closest("[data-profile-id]");
  if (!profileButton) return;
  event.preventDefault();
  await openProfile(profileButton.dataset.profileId);
});

profilesEl.addEventListener("input", (event) => {
  if (event.target.name !== "profile_search") return;
  profileSearch = event.target.value;
  document.getElementById("profile-list").innerHTML = filteredProfilesTemplate();
});

profilesEl.addEventListener("change", (event) => {
  if (!event.target.matches('[name="profile_type"]')) return;
  profileDraft[profileFormType] = profilesEl.querySelector('[name="profile_name"]').value;
  profileDraft.members = profilesEl.querySelector('[name="member_names"]').value;
  profileFormType = event.target.value;
  setStatus("");
  renderProfiles();
  profilesEl.querySelector('[name="profile_type"]:checked')?.focus();
});

topTabsEl.addEventListener("click", async (event) => {
  const button = event.target.closest("button[data-main-section]");
  if (!button) return;
  event.preventDefault();
  if (button.dataset.mainSection === "home") return renderTeacherHome();
  if (button.dataset.mainSection === "profiles") {
    setActiveMainSection("profiles");
    profileSearch = "";
    profileFormOpen = false;
    await loadProfiles();
    return;
  }
  if (button.dataset.mainSection === "reviews") {
    await loadLessonHistory({ resetFilters: true });
    return;
  }
  renderHelp();
});

detailEl.addEventListener("input", (event) => {
  if (event.target.matches("[data-required-manual-card]")) {
    updateCreateCardButton();
  }
  const draftCard = event.target.closest("[data-card-id]");
  if (draftCard) queueVocabularyEdit(draftCard);
});

detailEl.addEventListener("error", (event) => {
  if (!event.target.matches("img[data-safe-image]")) return;
  if (event.target.classList.contains("card-thumbnail")) hideBrokenImageRegion(event.target);
  else {
    event.target.removeAttribute("src");
    event.target.hidden = true;
  }
}, true);

detailEl.addEventListener("click", async (event) => {
  const studentTabButtonEl = event.target.closest("button[data-student-tab]");
  if (studentTabButtonEl) {
    event.preventDefault();
    profileRequestVersion += 1;
    cancelAllImageOptionsRequests();
    selectedStudentTab = studentTabButtonEl.dataset.studentTab;
    addFormOpen = false;
    await loadProfileTab();
    return;
  }
  const lesson = event.target.closest("button[data-open-lesson]");
  if (lesson) return openLesson(Number(lesson.dataset.openLesson), selectedProfile.id);
  const button = event.target.closest("button[data-action]");
  if (!button) return;
  try {
    if (button.dataset.action === "back-to-profiles") {
      cancelAllImageOptionsRequests();
      profileRequestVersion += 1;
      selectedProfile = null;
      setStatus("");
      renderProfiles();
    }
    if (button.dataset.action === "tab-draft") {
      currentTab = "draft";
      addFormOpen = false;
      renderSelectedProfile();
    }
    if (button.dataset.action === "tab-published") {
      currentTab = "published";
      addFormOpen = false;
      renderSelectedProfile();
    }
    if (button.dataset.action === "show-add-form") {
      addFormOpen = true;
      renderSelectedProfile();
    }
    if (button.dataset.action === "hide-add-form") {
      addFormOpen = false;
      renderSelectedProfile();
    }
    if (button.dataset.action === "create-card") {
      await createManualCard();
    }
    if (button.dataset.action === "delete-card") {
      await deleteCard(button.closest("[data-card-id]").dataset.cardId);
    }
    if (button.dataset.action === "toggle-images") {
      await toggleImageOptions(Number(button.closest("[data-card-id]").dataset.cardId));
    }
    if (button.dataset.action === "more-images") {
      await loadImageOptions(Number(button.closest("[data-card-id]").dataset.cardId), true);
    }
    if (button.dataset.action === "select-image") {
      await selectCardImage(
        Number(button.closest("[data-card-id]").dataset.cardId),
        button.dataset.imageId,
      );
    }
    if (button.dataset.action === "remove-image") {
      await removeCardImage(Number(button.closest("[data-card-id]").dataset.cardId));
    }
    if (button.dataset.action === "publish-all") {
      await publishAllDraftCards(button);
    }
    await handleProfileSettingsAction(button);
  } catch (error) {
    setStatus(`Ошибка: ${error.message}`);
  }
});

"""


def _page(*, demo: bool = False) -> str:
    demo_attributes = " data-lesson-demo" if demo else ""
    demo_note = '<p class="demo-note">Демо-урок. Правки сохраняются до перезагрузки страницы.</p>' if demo else ""
    demo_scripts = ""
    cabinet_switch = "" if demo else (
        '<button type="button" class="cabinet-switch" data-cabinet-switch="teacher" hidden>В кабинет ученицы</button>'
    )
    cabinet_switch_script = "" if demo else f"<script>{CABINET_SWITCH_SCRIPT}</script>"
    recording_steps = "".join(f"<li>{escape(step)}</li>" for step in ZOOM_RECORDING_STEPS)
    if demo:
        data = json.dumps(demo_lesson_data(), ensure_ascii=False).replace("<", "\\u003c")
        demo_scripts = f'<script type="application/json" id="demo-lesson-data">{data}</script><script>{DEMO_SCRIPT}</script>'
    return f"""<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#faf7fa">
  <title>TutorHelper — кабинет преподавателя</title>
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
  <style>{THEME_STYLE}
{STYLE}
{DASHBOARD_CSS}</style>
</head>
<body{demo_attributes}>
  <main class="page">
    {cabinet_header(teacher=True, switch=cabinet_switch, demo=demo)}
    {demo_note}
    <div id="status" class="status" role="status" aria-live="polite">Загрузка...</div>
    <section id="profiles"></section>
    <section id="profile-detail" class="hidden"></section>
    <section id="lesson-reviews" class="hidden"></section>
  </main>
  <nav id="top-tabs" class="bottom-nav" aria-label="Разделы преподавателя">
    <button type="button" data-main-section="home" data-glyph="home">Главная</button>
    <button type="button" data-main-section="reviews" data-glyph="lessons">Уроки</button>
    <button type="button" data-main-section="profiles" data-glyph="users">Ученики</button>
    <button type="button" data-main-section="help" data-glyph="user">Профиль</button>
  </nav>
  <template id="zoom-recording-help">
    <h3>Включите облачную запись и расшифровку</h3>
    <ol>{recording_steps}</ol>
    <p>{escape(ZOOM_RECORDING_NOTE)}</p>
    <a class="help-link" href="{ZOOM_RECORDING_GUIDE_URL}" target="_blank" rel="noopener noreferrer">Инструкция Zoom</a>
  </template>
  {demo_scripts}
  <script>{DASHBOARD_JS}</script>
  <script>{HOME_SCRIPT}</script>
  <script>{SCRIPT}</script>
  <script>{LESSON_SCRIPT}</script>
  <script>{PROFILE_SCRIPT}</script>
  {cabinet_switch_script}
</body>
</html>"""


@router.head("/teacher/cards", response_class=HTMLResponse)
def teacher_cards_webapp_head() -> str:
    return ""


@router.get("/teacher/cards", response_class=HTMLResponse)
def teacher_cards_webapp() -> str:
    return _page()


@router.get(TEACHER_DEMO_PATH, response_class=HTMLResponse)
def teacher_demo_webapp() -> str:
    return _page(demo=True)
