(function () {
  'use strict';

  function init() {
    var holder = document.getElementById('quill-editor');
    var input = document.getElementById('id_content');
    if (!holder || !input || typeof Quill === 'undefined') return;

    var uploadUrl = holder.getAttribute('data-upload-url');
    var videoUploadUrl = holder.getAttribute('data-video-upload-url');
    var videoStatus = document.getElementById('video-upload-status');
    registerVideoBlot();

    var quill = new Quill(holder, {
      theme: 'snow',
      placeholder: 'Tulis isi berita di sini…',
      modules: {
        toolbar: {
          container: [
            [{ header: [2, 3, false] }],
            ['bold', 'italic', 'underline', 'strike'],
            [{ list: 'ordered' }, { list: 'bullet' }],
            ['blockquote', 'code-block'],
            ['link', 'image', 'video'],
            ['clean']
          ]
        }
      }
    });

    function sync() {
      input.value = quill.root.innerHTML;
    }

    // Isi awal (mode edit)
    if (input.value && input.value.trim()) {
      try {
        quill.setContents(quill.clipboard.convert({ html: input.value }));
      } catch (e) {
        quill.root.innerHTML = input.value;
      }
    }
    sync();

    quill.on('text-change', sync);
    var form = input.form || input.closest('form');
    if (form) form.addEventListener('submit', sync);

    // Unggah gambar ke server, sisipkan URL hasilnya.
    var toolbar = quill.getModule('toolbar');
    if (toolbar && videoUploadUrl) setupVideoUpload(quill, toolbar, videoUploadUrl, videoStatus, form);
    if (toolbar && uploadUrl) {
      toolbar.addHandler('image', function () {
        var picker = document.createElement('input');
        picker.type = 'file';
        picker.accept = 'image/*';
        picker.onchange = function () {
          var file = picker.files && picker.files[0];
          if (!file) return;
          if (file.size > 5 * 1024 * 1024) {
            window.alert('Ukuran gambar maksimal 5 MB.');
            return;
          }
          var data = new FormData();
          data.append('image', file);
          var token = document.querySelector('input[name=csrfmiddlewaretoken]');
          var headers = token ? { 'X-CSRFToken': token.value } : {};

          fetch(uploadUrl, {
            method: 'POST',
            body: data,
            headers: headers,
            credentials: 'same-origin'
          })
            .then(function (res) {
              return res.json().then(function (body) {
                return { ok: res.ok, body: body };
              });
            })
            .then(function (res) {
              if (!res.ok || !res.body.url) {
                window.alert((res.body && res.body.error) || 'Gagal mengunggah gambar.');
                return;
              }
              var range = quill.getSelection(true) || { index: quill.getLength() };
              quill.insertEmbed(range.index, 'image', res.body.url, 'user');
              quill.setSelection(range.index + 1, 0, 'user');
            })
            .catch(function () {
              window.alert('Gagal mengunggah gambar.');
            });
        };
        picker.click();
      });
    }
  }

  // Format "video": <video controls src poster> berkas dari /media/ (menggantikan video iframe bawaan Quill),
  // supaya video yang sudah ada tidak hilang saat berita dibuka lagi di editor.
  function registerVideoBlot() {
    var BlockEmbed = Quill.import('blots/block/embed');
    class VideoBlot extends BlockEmbed {
      static create(value) {
        var node = super.create();
        var v = typeof value === 'string' ? { src: value } : (value || {});
        if (v.src) node.setAttribute('src', v.src);
        if (v.poster) node.setAttribute('poster', v.poster);
        node.setAttribute('controls', '');
        node.setAttribute('preload', 'metadata');
        node.setAttribute('playsinline', '');
        return node;
      }
      static value(node) {
        return { src: node.getAttribute('src') || '', poster: node.getAttribute('poster') || '' };
      }
    }
    VideoBlot.blotName = 'video';
    VideoBlot.tagName = 'VIDEO';
    Quill.register('formats/video', VideoBlot, true);
  }

  function csrfHeaders() {
    var token = document.querySelector('input[name=csrfmiddlewaretoken]');
    return token ? { 'X-CSRFToken': token.value } : {};
  }

  function setupVideoUpload(quill, toolbar, uploadUrl, statusEl, form) {
    var MAX = 100 * 1024 * 1024;
    var submitBtn = form ? form.querySelector('[type=submit]') : null;
    var pending = 0;

    function say(text, isError) {
      if (!statusEl) return;
      statusEl.textContent = text || '';
      statusEl.style.color = isError ? '#dc2626' : '#4f46e5';
    }
    function busy(delta) {
      pending += delta;
      if (submitBtn) submitBtn.disabled = pending > 0;
    }
    function insert(res) {
      var range = quill.getSelection(true) || { index: quill.getLength() };
      quill.insertEmbed(range.index, 'video', { src: res.url, poster: res.poster || '' }, 'user');
      quill.setSelection(range.index + 1, 0, 'user');
    }
    function poll(statusUrl, name, tries) {
      fetch(statusUrl, { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (res) {
          if (res.status === 'ready') {
            insert(res); busy(-1); say('✅ Video "' + name + '" sudah disisipkan.');
          } else if (res.status === 'error' || res.status === 'unknown' || tries > 400) {
            busy(-1); say('❌ ' + (res.error || 'Video gagal diproses.'), true);
          } else {
            say('⏳ Memproses video "' + name + '"… (bisa beberapa menit, jangan tutup halaman ini)');
            setTimeout(function () { poll(statusUrl, name, tries + 1); }, 3000);
          }
        })
        .catch(function () { setTimeout(function () { poll(statusUrl, name, tries + 1); }, 5000); });
    }

    toolbar.addHandler('video', function () {
      var picker = document.createElement('input');
      picker.type = 'file';
      picker.accept = 'video/*,.mov,.mkv';
      picker.onchange = function () {
        var file = picker.files && picker.files[0];
        if (!file) return;
        if (file.size > MAX) { window.alert('Ukuran video maksimal 100 MB.'); return; }
        var data = new FormData();
        data.append('video', file);
        var xhr = new XMLHttpRequest();
        xhr.open('POST', uploadUrl);
        var h = csrfHeaders();
        Object.keys(h).forEach(function (k) { xhr.setRequestHeader(k, h[k]); });
        xhr.upload.onprogress = function (e) {
          if (e.lengthComputable) say('⬆ Mengunggah "' + file.name + '"… ' + Math.round(e.loaded * 100 / e.total) + '%');
        };
        xhr.onload = function () {
          var body = {};
          try { body = JSON.parse(xhr.responseText); } catch (e) { /* bukan JSON (mis. 413 dari nginx) */ }
          if (xhr.status !== 200 || !body.status_url) {
            busy(-1);
            say('❌ ' + (body.error || (xhr.status === 413 ? 'Ukuran video terlalu besar.' : 'Gagal mengunggah video.')), true);
            return;
          }
          poll(body.status_url, file.name, 0);
        };
        xhr.onerror = function () { busy(-1); say('❌ Gagal mengunggah video.', true); };
        busy(1);
        say('⬆ Mengunggah "' + file.name + '"… 0%');
        xhr.send(data);
      };
      picker.click();
    });
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
