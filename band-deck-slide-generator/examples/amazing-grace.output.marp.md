---
marp: true
theme: default
paginate: true
size: 16:9
---

<style>
/* Override Marp's default theme ``body { background: #000; }``. Our CSS is
appended after Marp's in document order, so this wins by cascade and keeps
the embedded preview iframe on a light surface even where slide SVGs don't
fully cover the viewport. */
body { background: #ffffff; color: #1f2937; }
section {
  --brand-stamp: url("data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCAyNTQgNDAiIHJvbGU9ImltZyIgYXJpYS1sYWJlbGxlZGJ5PSJ0aXRsZSI+CiAgPHRpdGxlIGlkPSJ0aXRsZSI+QmFuZC1EZWNrPC90aXRsZT4KICA8ZGVmcz4KICAgIDxsaW5lYXJHcmFkaWVudCBpZD0iYmQtcy10aWxlIiB4MT0iOCIgeTE9IjMiIHgyPSI1NiIgeTI9IjYyIiBncmFkaWVudFVuaXRzPSJ1c2VyU3BhY2VPblVzZSI+CiAgICAgIDxzdG9wIHN0b3AtY29sb3I9IiM0MzM4Y2EiLz4KICAgICAgPHN0b3Agb2Zmc2V0PSIuNTUiIHN0b3AtY29sb3I9IiM0YzFkOTUiLz4KICAgICAgPHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjMzUxNTdlIi8+CiAgICA8L2xpbmVhckdyYWRpZW50PgogICAgPHJhZGlhbEdyYWRpZW50IGlkPSJiZC1zLWdsb3ciIGN4PSIwIiBjeT0iMCIgcj0iMSIgZ3JhZGllbnRVbml0cz0idXNlclNwYWNlT25Vc2UiIGdyYWRpZW50VHJhbnNmb3JtPSJ0cmFuc2xhdGUoNTYgNTkpIHJvdGF0ZSgtMTQwKSBzY2FsZSgzNSkiPgogICAgICA8c3RvcCBzdG9wLWNvbG9yPSIjZmI5MjNjIiBzdG9wLW9wYWNpdHk9Ii41NSIvPgogICAgICA8c3RvcCBvZmZzZXQ9IjEiIHN0b3AtY29sb3I9IiNmYjkyM2MiIHN0b3Atb3BhY2l0eT0iMCIvPgogICAgPC9yYWRpYWxHcmFkaWVudD4KICAgIDxsaW5lYXJHcmFkaWVudCBpZD0iYmQtcy1iZWFtIiB4MT0iMjYiIHkxPSIxNCIgeDI9IjU0IiB5Mj0iNDQiIGdyYWRpZW50VW5pdHM9InVzZXJTcGFjZU9uVXNlIj4KICAgICAgPHN0b3Agc3RvcC1jb2xvcj0iI2ZmZmRmOCIvPgogICAgICA8c3RvcCBvZmZzZXQ9IjEiIHN0b3AtY29sb3I9IiNmM2U4ZDUiLz4KICAgIDwvbGluZWFyR3JhZGllbnQ+CiAgICA8bGluZWFyR3JhZGllbnQgaWQ9ImJkLXMtaGVhZCIgeDE9IjE0IiB5MT0iMzQiIHgyPSI1MiIgeTI9IjUwIiBncmFkaWVudFVuaXRzPSJ1c2VyU3BhY2VPblVzZSI+CiAgICAgIDxzdG9wIHN0b3AtY29sb3I9IiNmY2QzNGQiLz4KICAgICAgPHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjZjU5ZTBiIi8+CiAgICA8L2xpbmVhckdyYWRpZW50PgogICAgPGNsaXBQYXRoIGlkPSJiZC1zLWNsaXAiPgogICAgICA8cmVjdCB4PSIyIiB5PSIyIiB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIHJ4PSIxNyIvPgogICAgPC9jbGlwUGF0aD4KICA8L2RlZnM+CiAgPGcgdHJhbnNmb3JtPSJ0cmFuc2xhdGUoMCA0KSBzY2FsZSguNSkiPgogICAgPGcgY2xpcC1wYXRoPSJ1cmwoI2JkLXMtY2xpcCkiPgogICAgICA8cmVjdCB4PSIyIiB5PSIyIiB3aWR0aD0iNjAiIGhlaWdodD0iNjAiIGZpbGw9InVybCgjYmQtcy10aWxlKSIvPgogICAgICA8Y2lyY2xlIGN4PSI1NiIgY3k9IjU5IiByPSIzNSIgZmlsbD0idXJsKCNiZC1zLWdsb3cpIi8+CiAgICAgIDxjaXJjbGUgY3g9IjUwIiBjeT0iMTAiIHI9IjIyIiBmaWxsPSJub25lIiBzdHJva2U9IiNmZmYiIHN0cm9rZS1vcGFjaXR5PSIuMDgiIHN0cm9rZS13aWR0aD0iMS41Ii8+CiAgICAgIDxjaXJjbGUgY3g9IjUwIiBjeT0iMTAiIHI9IjMxIiBmaWxsPSJub25lIiBzdHJva2U9IiNmZmYiIHN0cm9rZS1vcGFjaXR5PSIuMDYiIHN0cm9rZS13aWR0aD0iMS41Ii8+CiAgICAgIDxwYXRoIGQ9Ik0yOCA0Mi41VjE5LjVMNTIgMTRWMzcuNSIgZmlsbD0ibm9uZSIgc3Ryb2tlPSJ1cmwoI2JkLXMtYmVhbSkiIHN0cm9rZS13aWR0aD0iNS4yIiBzdHJva2UtbGluZWNhcD0icm91bmQiIHN0cm9rZS1saW5lam9pbj0icm91bmQiLz4KICAgICAgPHJlY3QgeD0iMTEuNSIgeT0iMzcuNSIgd2lkdGg9IjE3IiBoZWlnaHQ9IjEyLjUiIHJ4PSI0LjgiIHRyYW5zZm9ybT0icm90YXRlKC0xMiAyMCA0My43NSkiIGZpbGw9InVybCgjYmQtcy1oZWFkKSIvPgogICAgICA8cmVjdCB4PSIzNi41IiB5PSIzMiIgd2lkdGg9IjE3IiBoZWlnaHQ9IjEyLjUiIHJ4PSI0LjgiIHRyYW5zZm9ybT0icm90YXRlKC0xMiA0NSAzOC4yNSkiIGZpbGw9InVybCgjYmQtcy1oZWFkKSIvPgogICAgICA8cGF0aCBkPSJNMTcuMiA0My40bDYtMS4zTTQyLjIgMzcuOWw2LTEuMyIgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZmZmYWYwIiBzdHJva2Utb3BhY2l0eT0iLjc1IiBzdHJva2Utd2lkdGg9IjEuOCIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIi8+CiAgICA8L2c+CiAgPC9nPgogIDxwYXRoIHRyYW5zZm9ybT0idHJhbnNsYXRlKDQwLjYgMzMuMikgc2NhbGUoLjM2KSIgZmlsbD0iIzIzMWY1ZSIgZD0iTTYuNiAwVi03NC41SDM4LjFRNDUuOCAtNzQuNSA1MS4zIC03MS45UTU2LjggLTY5LjMgNTkuNyAtNjQuNVE2Mi42IC01OS42IDYyLjYgLTUyLjdRNjIuNiAtNDcuOCA1OS45IC00My40UTU3LjIgLTM4LjkgNTEgLTM1LjlWLTQzLjVRNTYuOSAtNDEuMiA2MC4xIC0zOFE2My4zIC0zNC44IDY0LjUgLTMxLjFRNjUuNyAtMjcuMyA2NS43IC0yMy4yUTY1LjcgLTEyLjIgNTguNCAtNi4xUTUxLjEgMCAzOC4xIDBaTTIyLjEgLTEzLjVIMzkuOVE0NC42IC0xMy41IDQ3LjQgLTE2LjJRNTAuMiAtMTguOSA1MC4yIC0yMy4yUTUwLjIgLTI3LjYgNDcuNCAtMzAuM1E0NC42IC0zMyAzOS45IC0zM0gyMi4xWk0yMi4xIC00Ni41SDM5LjJRNDIuOCAtNDYuNSA0NSAtNDguNVE0Ny4xIC01MC42IDQ3LjEgLTU0UTQ3LjEgLTU3LjQgNDUgLTU5LjVRNDIuOCAtNjEuNSAzOS4yIC02MS41SDIyLjFaIE05MS40IDEuMlE4NS41IDEuMiA4MS4yIC0wLjdRNzYuOSAtMi42IDc0LjYgLTYuMlE3Mi4zIC05LjcgNzIuMyAtMTQuNlE3Mi4zIC0xOS4yIDc0LjQgLTIyLjhRNzYuNSAtMjYuMyA4MC44IC0yOC43UTg1LjIgLTMxLjEgOTEuNyAtMzIuMUwxMDguNCAtMzQuOFYtMjMuOEw5NC40IC0yMS4zUTkxLjIgLTIwLjcgODkuNSAtMTkuMlE4Ny44IC0xNy44IDg3LjggLTE1LjFRODcuOCAtMTIuNiA4OS43IC0xMS4yUTkxLjYgLTkuOCA5NC40IC05LjhROTguMSAtOS44IDEwMC45IC0xMS40UTEwMy43IC0xMyAxMDUuMiAtMTUuOFExMDYuOCAtMTguNSAxMDYuOCAtMjEuOFYtMzZRMTA2LjggLTM5LjEgMTA0LjQgLTQxLjJRMTAxLjkgLTQzLjMgOTcuNyAtNDMuM1E5My43IC00My4zIDkwLjcgLTQxLjFRODcuNiAtMzguOSA4Ni4yIC0zNS4zTDc0LjIgLTQxUTc1LjggLTQ1LjYgNzkuMyAtNDguOVE4Mi44IC01Mi4yIDg3LjcgLTU0UTkyLjYgLTU1LjggOTguNCAtNTUuOFExMDUuMyAtNTUuOCAxMTAuNiAtNTMuM1ExMTUuOSAtNTAuOCAxMTguOSAtNDYuNFExMjEuOCAtNDEuOSAxMjEuOCAtMzZWMEgxMDcuOFYtOC44TDExMS4yIC05LjRRMTA4LjggLTUuOCAxMDUuOSAtMy41UTEwMyAtMS4xIDk5LjQgMC4xUTk1LjggMS4yIDkxLjQgMS4yWiBNMTMyLjggMFYtNTQuNkgxNDYuOFYtNDMuOEwxNDYgLTQ2LjJRMTQ3LjkgLTUxLjEgMTUyLjIgLTUzLjVRMTU2LjQgLTU1LjggMTYyLjEgLTU1LjhRMTY4LjMgLTU1LjggMTczIC01My4yUTE3Ny42IC01MC42IDE4MC4yIC00NlExODIuOCAtNDEuMyAxODIuOCAtMzUuMVYwSDE2Ny44Vi0zMS45UTE2Ny44IC0zNS4xIDE2Ni42IC0zNy40UTE2NS4zIC0zOS43IDE2MyAtNDFRMTYwLjggLTQyLjMgMTU3LjggLTQyLjNRMTU0LjkgLTQyLjMgMTUyLjYgLTQxUTE1MC4zIC0zOS43IDE0OS4xIC0zNy40UTE0Ny44IC0zNS4xIDE0Ny44IC0zMS45VjBaIE0yMTguNCAxLjJRMjEwLjQgMS4yIDIwNC4xIC0yLjZRMTk3LjggLTYuNCAxOTQuMiAtMTIuOVExOTAuNSAtMTkuNCAxOTAuNSAtMjcuM1ExOTAuNSAtMzUuMyAxOTQuMiAtNDEuOFExOTcuOSAtNDguMiAyMDQuMiAtNTJRMjEwLjUgLTU1LjggMjE4LjMgLTU1LjhRMjI0LjMgLTU1LjggMjI5IC01My42UTIzMy42IC01MS4zIDIzNi4zIC00Ny4yTDIzNCAtNDQuMlYtNzUuN0gyNDlWMEgyMzVWLTEwTDIzNi40IC02LjlRMjMzLjYgLTIuOSAyMjguOCAtMC45UTIyNCAxLjIgMjE4LjQgMS4yWk0yMjAuMiAtMTIuM1EyMjQuMyAtMTIuMyAyMjcuNCAtMTQuMlEyMzAuNSAtMTYuMSAyMzIuMyAtMTkuNVEyMzQgLTIyLjkgMjM0IC0yNy4zUTIzNCAtMzEuNyAyMzIuMyAtMzUuMVEyMzAuNSAtMzguNSAyMjcuNCAtNDAuNFEyMjQuMyAtNDIuMyAyMjAuMiAtNDIuM1EyMTYuMSAtNDIuMyAyMTIuOSAtNDAuNFEyMDkuNiAtMzguNCAyMDcuOCAtMzUuMVEyMDYgLTMxLjcgMjA2IC0yNy4zUTIwNiAtMjIuOSAyMDcuOCAtMTkuNVEyMDkuNiAtMTYuMSAyMTIuOSAtMTQuMlEyMTYuMSAtMTIuMyAyMjAuMiAtMTIuM1ogTTI2My43IC0yMC44Vi0zMy44SDMwOC43Vi0yMC44WiBNMzI0LjUgMFYtNzQuNUgzNDguOFEzNjAuOSAtNzQuNSAzNjkuOCAtNjkuN1EzNzguNyAtNjQuOSAzODMuNiAtNTYuNVEzODguNSAtNDguMSAzODguNSAtMzcuM1EzODguNSAtMjYuNSAzODMuNiAtMTguMVEzNzguNyAtOS42IDM2OS44IC00LjhRMzYwLjkgMCAzNDguOCAwWk0zNDAgLTEzLjVIMzQ5LjJRMzU2LjUgLTEzLjUgMzYxLjggLTE2LjVRMzY3LjEgLTE5LjQgMzcwIC0yNC43UTM3MyAtMzAuMSAzNzMgLTM3LjNRMzczIC00NC42IDM3MC4xIC00OS45UTM2Ny4xIC01NS4yIDM2MS44IC01OC4xUTM1Ni41IC02MSAzNDkuMiAtNjFIMzQwWiBNNDIzLjYgMS4yUTQxNC45IDEuMiA0MDguNSAtMi42UTQwMi4xIC02LjUgMzk4LjYgLTEzUTM5NS4xIC0xOS41IDM5NS4xIC0yNy40UTM5NS4xIC0zNS42IDM5OC44IC00MlE0MDIuNCAtNDguNCA0MDguNiAtNTIuMVE0MTQuOCAtNTUuOCA0MjIuNiAtNTUuOFE0MjkuMSAtNTUuOCA0MzQuMSAtNTMuOFE0MzkuMSAtNTEuNyA0NDIuNSAtNDhRNDQ2IC00NC4zIDQ0Ny44IC0zOS41UTQ0OS42IC0zNC42IDQ0OS42IC0yOC45UTQ0OS42IC0yNy4zIDQ0OS40IC0yNS44UTQ0OS4zIC0yNC4yIDQ0OC45IC0yMy4xSDQwOFYtMzQuMUg0NDAuNEw0MzMuMyAtMjguOVE0MzQuMyAtMzMuMiA0MzMuMiAtMzYuNlE0MzIuMSAtMzkuOSA0MjkuMyAtNDEuOVE0MjYuNiAtNDMuOCA0MjIuNiAtNDMuOFE0MTguNyAtNDMuOCA0MTUuOSAtNDEuOVE0MTMuMSAtNDAgNDExLjcgLTM2LjNRNDEwLjMgLTMyLjYgNDEwLjYgLTI3LjNRNDEwLjIgLTIyLjcgNDExLjcgLTE5LjJRNDEzLjIgLTE1LjcgNDE2LjMgLTEzLjhRNDE5LjQgLTExLjggNDIzLjggLTExLjhRNDI3LjggLTExLjggNDMwLjYgLTEzLjRRNDMzLjUgLTE1IDQzNS4xIC0xNy44TDQ0Ny4xIC0xMi4xUTQ0NS41IC04LjEgNDQyIC01LjFRNDM4LjYgLTIuMSA0MzMuOSAtMC40UTQyOS4yIDEuMiA0MjMuNiAxLjJaIE00ODUuMiAxLjJRNDc3IDEuMiA0NzAuNCAtMi42UTQ2My45IC02LjMgNDYwIC0xMi44UTQ1Ni4yIC0xOS4zIDQ1Ni4yIC0yNy40UTQ1Ni4yIC0zNS41IDQ2MCAtNDJRNDYzLjggLTQ4LjQgNDcwLjQgLTUyLjFRNDc3IC01NS44IDQ4NS4yIC01NS44UTQ5MS4zIC01NS44IDQ5Ni41IC01My43UTUwMS43IC01MS42IDUwNS40IC00Ny45UTUwOS4xIC00NC4xIDUxMC43IC0zOUw0OTcuNyAtMzMuNFE0OTYuMyAtMzcuNSA0OTIuOSAtMzkuOVE0ODkuNiAtNDIuMyA0ODUuMiAtNDIuM1E0ODEuMyAtNDIuMyA0NzguMiAtNDAuNFE0NzUuMiAtMzguNSA0NzMuNCAtMzUuMVE0NzEuNyAtMzEuNyA0NzEuNyAtMjcuM1E0NzEuNyAtMjIuOSA0NzMuNCAtMTkuNVE0NzUuMiAtMTYuMSA0NzguMiAtMTQuMlE0ODEuMyAtMTIuMyA0ODUuMiAtMTIuM1E0ODkuNyAtMTIuMyA0OTMgLTE0LjdRNDk2LjMgLTE3LjEgNDk3LjcgLTIxLjJMNTEwLjcgLTE1LjVRNTA5LjIgLTEwLjcgNTA1LjUgLTYuOVE1MDEuOCAtMy4xIDQ5Ni42IC0wLjlRNDkxLjQgMS4yIDQ4NS4yIDEuMlogTTUxOS41IDBWLTc1LjdINTM0LjVWLTI3LjJMNTI4LjkgLTI5TDU1MyAtNTQuNkg1NzEuNUw1NTEuNyAtMzIuNkw1NzEuNCAwSDU1NC40TDUzNy45IC0yNy43TDU0Ni42IC0yOS45TDUyOS45IC0xMS43TDUzNC41IC0yMC40VjBaIi8+Cjwvc3ZnPgo=");
  font-family: Arial, sans-serif;
  color: #1f2937;
  padding: 34px 42px;
  position: relative;
  background-color: #faf7f1;
  background-image:
    linear-gradient(90deg, #4f46e5 0%, #7c3aed 46%, #f59e0b 100%),
    radial-gradient(ellipse 48% 72% at 94% 4%, rgba(99, 102, 241, 0.16), rgba(124, 58, 237, 0.05) 44%, transparent 72%),
    radial-gradient(ellipse 46% 64% at 4% 96%, rgba(245, 158, 11, 0.14), transparent 70%),
    radial-gradient(ellipse 58% 58% at 28% 18%, rgba(255, 255, 255, 0.72), transparent 72%),
    linear-gradient(155deg, #fffdf9 0%, #f7f2e8 60%, #f3ecdf 100%);
  background-repeat: no-repeat;
  background-size: 100% 6px, 100% 100%, 100% 100%, 100% 100%, 100% 100%;
  background-position: top left, center, center, center, center;
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
/* Quiet corner motif: warm centre and fine rings like a record groove or
sound wave. It stays inside the slide bounds and fades into the paper. */
section::before {
  content: "";
  position: absolute;
  right: 0;
  bottom: 0;
  width: 360px;
  height: 320px;
  background:
    radial-gradient(circle at 100% 100%, rgba(245, 158, 11, 0.2) 0 30px, transparent 31px),
    repeating-radial-gradient(circle at 100% 100%, rgba(79, 70, 229, 0.075) 0 2px, transparent 2px 30px);
  -webkit-mask-image: radial-gradient(circle at 100% 100%, #000 0 200px, transparent 350px);
  mask-image: radial-gradient(circle at 100% 100%, #000 0 200px, transparent 350px);
  opacity: 0.9;
  pointer-events: none;
  z-index: 0;
}
section > * { position: relative; z-index: 1; }
section::after { color: #3730a3; font-family: Arial, sans-serif; font-size: 14px; font-weight: 800; }
h1 { color: #312e81; font-size: 44px; margin: 0 0 12px; letter-spacing: -0.02em; }
h2 { color: #312e81; font-size: 36px; margin: 0 0 10px; letter-spacing: -0.015em; }
.line { font-family: "Courier New", monospace; font-size: 30px; line-height: 1.25; margin: 10px 0; }
.lyric-row { line-height: 1.25; }
.lyric { color: #1f2937; }
.scripture { color: #7c3aed; font-style: italic; font-weight: 700; }
.line--lyrics .scripture { font-family: Georgia, "Times New Roman", serif; font-weight: 600; }
.slide-footer { position: absolute; left: 42px; bottom: 13px; z-index: 2; margin: 0; display: flex; flex-wrap: wrap; gap: 0 12px; font-family: Arial, sans-serif; font-size: 12px; line-height: 1.2; color: #52525b; max-width: 60%; }

.meta { display: flex; flex-wrap: wrap; gap: 18px; font-size: 18px; font-weight: 700; color: #4338ca; border-bottom: 1px solid rgba(79, 70, 229, 0.2); padding-bottom: 8px; margin-bottom: 16px; }
.layout { display: grid; grid-template-columns: 2.1fr 0.9fr; gap: 22px; }
.layout--solo { display: block; }
.line--lyrics { font-family: Arial, sans-serif; line-height: 1.35; }
.line--lyrics .lyric-row { white-space: pre-wrap; }
.chord-row, .lyric-row { white-space: pre; }
.chord-row { min-height: 1em; line-height: 1; }
.chord { color: #9a3412; font-weight: 800; }
.chord sup { font-size: 0.65em; line-height: 0; vertical-align: baseline; position: relative; top: -0.4em; }
.chord .bass { color: #4b5563; font-weight: 700; }
.slide-sidebar { font-size: 18px; line-height: 1.5; }
.current { background: #e0e7ff; color: #3730a3; font-weight: 800; padding: 2px 8px; border-radius: 999px; }
.cue-box { background: rgba(255, 255, 255, 0.74); border-left: 5px solid #4f46e5; border-radius: 0 10px 10px 0; padding: 12px 14px; font-size: 21px; line-height: 1.35; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.1), 0 12px 26px -24px rgba(30, 27, 75, 0.55); }
.notes { margin-top: 14px; font-size: 20px; line-height: 1.35; color: #52525b; }
.credits { display: flex; flex-wrap: wrap; gap: 10px 18px; align-items: baseline; }
.brand-lockup { margin: 0 0 18px; }
.brand-lockup::before { content: ""; display: block; width: 159px; height: 25px; background: var(--brand-stamp) center / contain no-repeat; }
.navigation-strip { display: flex; flex-wrap: wrap; gap: 14px; font-size: 16px; color: #3f3f46; background: rgba(255, 255, 255, 0.7); padding: 8px 12px; border-radius: 12px; margin-bottom: 12px; box-shadow: inset 0 0 0 1px rgba(79, 70, 229, 0.13), 0 10px 22px -22px rgba(30, 27, 75, 0.45); }
.navigation-strip .current { background: linear-gradient(135deg, #4f46e5 0%, #6d28d9 100%); color: #ffffff; box-shadow: 0 6px 14px -8px rgba(79, 70, 229, 0.8); }
</style>
<div class="brand-lockup" role="img" aria-label="Band-Deck"></div>

# Amazing Grace

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

**Authors:** John Newton  

<div class="cue-box">Restrained opening; build dynamics through the verses.<br>Substitute &lt;licensed verse line 1&gt; with the public-domain lyric before rehearsal.</div>

<div class="notes credits"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Intro

<div class="navigation-strip"><span class="current">Intro</span><span>Intro</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="lyric-row"><span class="lyric">| G D C G |</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">1 bar per chord</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Intro

<div class="navigation-strip"><span>Intro</span><span class="current">Intro</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="lyric-row"><span class="lyric">| G D C G |</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">1 bar per chord</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Verse

<div class="navigation-strip"><span>Intro</span><span>Intro</span><span class="current">Verse</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 1&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">C</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 2&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 3&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">D</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 4&gt;</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">Restrained</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Verse

<div class="navigation-strip"><span>Intro</span><span>Intro</span><span>Verse</span><span class="current">Verse</span><span>Verse</span><span>Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 1&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">C</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 2&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 3&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">D</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 4&gt;</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">Add harmony</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Verse

<div class="navigation-strip"><span>Intro</span><span>Intro</span><span>Verse</span><span>Verse</span><span class="current">Verse</span><span>Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 1&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">C</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 2&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 3&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">D</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 4&gt;</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">Build slightly</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Verse

<div class="navigation-strip"><span>Intro</span><span>Intro</span><span>Verse</span><span>Verse</span><span>Verse</span><span class="current">Verse</span><span>Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 1&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">C</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 2&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 3&gt;</span></div></div>
<div class="line"><div class="chord-row"><span class="chord">D</span></div><div class="lyric-row"><span class="lyric">&lt;licensed verse line 4&gt;</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">Full band</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>

---

## Ending

<div class="navigation-strip"><span>Intro</span><span>Intro</span><span>Verse</span><span>Verse</span><span>Verse</span><span>Verse</span><span class="current">Ending</span></div>

<div class="meta"><span>Display Key: G</span><span>Target Key: G</span><span>Time: 4/4</span><span>Capo: none</span></div>

<div class="layout">
<div>
<div class="line"><div class="chord-row"><span class="chord">G</span></div><div class="lyric-row"><span class="lyric">&lt;licensed ending line&gt;</span></div></div>
</div>
<div class="slide-sidebar">
<div class="cue-box slide-notes">Stop together on the final chord.</div>
</div>
</div>

<div class="slide-footer"><span>Public domain (written 1772). Confirm source clarity before redistribution.</span></div>