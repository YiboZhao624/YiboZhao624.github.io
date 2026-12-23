const container = document.getElementById('cv-pages');
const status = document.getElementById('cv-status');

function appendPage(page, number, count) {
  const figure = document.createElement('figure');
  figure.className = 'cv-sheet';
  const caption = document.createElement('figcaption');
  caption.textContent = `${number} / ${count}`;
  figure.append(page, caption);
  container.append(figure);
}

async function renderPDF() {
  const pdfjs = await import('./pdfjs/pdf.js');
  pdfjs.GlobalWorkerOptions.workerSrc = new URL('./pdfjs/pdf.worker.js', import.meta.url).href;
  const pdf = await pdfjs.getDocument({ url: container.dataset.pdfUrl }).promise;

  for (let number = 1; number <= pdf.numPages; number++) {
    const page = await pdf.getPage(number);
    const baseViewport = page.getViewport({ scale: 1 });
    // Render sharply at desktop width; CSS scales the result to smaller screens.
    const viewport = page.getViewport({ scale: 820 / baseViewport.width });
    const pixelRatio = Math.min(window.devicePixelRatio || 1, 2);
    const canvas = document.createElement('canvas');
    canvas.width = Math.ceil(viewport.width * pixelRatio);
    canvas.height = Math.ceil(viewport.height * pixelRatio);
    canvas.setAttribute('role', 'img');
    canvas.setAttribute('aria-label', `CV page ${number} of ${pdf.numPages}`);
    await page.render({
      canvasContext: canvas.getContext('2d'),
      viewport,
      transform: [pixelRatio, 0, 0, pixelRatio, 0, 0],
    }).promise;
    appendPage(canvas, number, pdf.numPages);
  }
}

// Some browsers hand PDF requests to a download manager and return an empty response.
async function renderImages() {
  const pages = await Promise.all([1, 2].map(async number => {
    const img = new Image();
    img.src = container.dataset.pdfUrl.replace(/\.pdf$/, '-page-' + number + '.webp');
    img.alt = 'CV page ' + number;
    await img.decode();
    return img;
  }));
  container.replaceChildren();
  pages.forEach((img, i) => appendPage(img, i + 1, pages.length));
}

try {
  await renderPDF().catch(renderImages);
  status.textContent = '';
  status.hidden = true;
} catch (error) {
  status.textContent = 'The preview could not be loaded. Please use Download PDF to view the CV.';
  console.error('CV preview failed:', error);
} finally {
  container.setAttribute('aria-busy', 'false');
}
