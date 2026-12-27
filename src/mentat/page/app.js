/* Built by ui/build.mjs from ui/src: change the source, not this file.
   Contains solid-js, @solidjs/web and @solidjs/signals (Copyright (c) 2023-2025 Ryan Carniato).
   MIT License

   Copyright (c) 2016-2025 Ryan Carniato

   Permission is hereby granted, free of charge, to any person obtaining a copy
   of this software and associated documentation files (the "Software"), to deal
   in the Software without restriction, including without limitation the rights
   to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
   copies of the Software, and to permit persons to whom the Software is
   furnished to do so, subject to the following conditions:

   The above copyright notice and this permission notice shall be included in all
   copies or substantial portions of the Software.

   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
   IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
   FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
   AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
   LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
   OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
   SOFTWARE. */
(() => {
  var __defProp = Object.defineProperty;
  var __export = (target, all) => {
    for (var name in all)
      __defProp(target, name, { get: all[name], enumerable: true });
  };

  // src/app/Dialogs.tsx
  var Dialogs_exports = {};
  __export(Dialogs_exports, {
    askText: () => askText,
    confirm: () => confirm,
    mountDialogs: () => mountDialogs,
    notice: () => notice,
    pick: () => pick,
    pickFolder: () => pickFolder
  });
  async function pick(_o) {
    return null;
  }
  async function confirm(_text, _yes, _danger = false) {
    return false;
  }
  async function askText(_o) {
    return null;
  }
  async function pickFolder(_o) {
    return null;
  }
  function notice(_n) {
  }
  function mountDialogs() {
  }

  // src/app/Files.tsx
  var Files_exports = {};
  __export(Files_exports, {
    mountFiles: () => mountFiles,
    openChanges: () => openChanges,
    openFile: () => openFile
  });
  function openFile(_path, _line = 0) {
  }
  function openChanges() {
  }
  function mountFiles() {
  }

  // src/app/Left.tsx
  var Left_exports = {};
  __export(Left_exports, {
    mountLeft: () => mountLeft
  });
  function mountLeft() {
  }

  // src/app/main.tsx
  var main_exports = {};

  // src/app/menus.ts
  function mountMenus() {
  }

  // src/app/main.tsx
  for (const mount of [
    mountDialogs,
    mountFiles,
    mountMenus,
    mountLeft
  ]) mount();

  // src/app/app.js
  window.mentatApp = { Dialogs: Dialogs_exports, Files: Files_exports, Left: Left_exports, main: main_exports };
})();
