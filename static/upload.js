const form = document.getElementById('upload-form');
const input = document.getElementById('video');
const youtubeInput = document.getElementById('youtube-url');
const timestampsInput = document.getElementById('timestamps');
const uploadPanel = document.getElementById('upload-panel');
const youtubePanel = document.getElementById('youtube-panel');
const timestampsPanel = document.getElementById('timestamps-panel');
const tabUpload = document.getElementById('tab-upload');
const tabYoutube = document.getElementById('tab-youtube');
const submitLabel = document.getElementById('submit-label');
const responseArea = document.getElementById('response-area');
const modeRadios = document.querySelectorAll('input[name="extraction_mode"]');

let activeSource = 'upload';

function setSource(source) {
    activeSource = source;
    const isYoutube = source === 'youtube';

    uploadPanel.classList.toggle('hidden', isYoutube);
    youtubePanel.classList.toggle('hidden', !isYoutube);

    input.disabled = isYoutube;
    input.required = !isYoutube;
    youtubeInput.disabled = !isYoutube;
    youtubeInput.required = isYoutube;

    form.action = isYoutube ? '/youtube-upload' : '/video-upload';
    submitLabel.textContent = isYoutube ? 'Download & Process Video' : 'Process Video';

    tabUpload.setAttribute('aria-selected', String(!isYoutube));
    tabYoutube.setAttribute('aria-selected', String(isYoutube));

    tabUpload.classList.toggle('bg-white', !isYoutube);
    tabUpload.classList.toggle('text-indigo-600', !isYoutube);
    tabUpload.classList.toggle('shadow-sm', !isYoutube);
    tabUpload.classList.toggle('text-gray-600', isYoutube);

    tabYoutube.classList.toggle('bg-white', isYoutube);
    tabYoutube.classList.toggle('text-indigo-600', isYoutube);
    tabYoutube.classList.toggle('shadow-sm', isYoutube);
    tabYoutube.classList.toggle('text-gray-600', !isYoutube);

    responseArea.textContent = '';
}

function updateExtractionMode() {
    const selected = document.querySelector('input[name="extraction_mode"]:checked');
    const useTimestamps = selected && selected.value === 'timestamps';
    timestampsPanel.classList.toggle('hidden', !useTimestamps);
    timestampsInput.disabled = !useTimestamps;
    timestampsInput.required = useTimestamps;
}

function updateFileName() {
    const fileNameDiv = document.getElementById('file-name');
    fileNameDiv.textContent = input.files.length ? `Selected file: ${input.files[0].name}` : '';
    fileNameDiv.classList.toggle('hidden', input.files.length === 0);
}

tabUpload.addEventListener('click', () => setSource('upload'));
tabYoutube.addEventListener('click', () => setSource('youtube'));
modeRadios.forEach((radio) => radio.addEventListener('change', updateExtractionMode));
input.addEventListener('change', updateFileName);

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const spinner = document.getElementById('spinner');
    button.disabled = true;
    spinner.classList.remove('hidden');
    form.setAttribute('aria-busy', 'true');
    responseArea.textContent =
        activeSource === 'youtube' ? 'Downloading and processing YouTube video…' : 'Processing video…';
    try {
        const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
        const contentType = (response.headers.get('Content-Type') || '').split(';')[0];
        if (response.ok && contentType === 'application/pdf') {
            const url = URL.createObjectURL(await response.blob());
            const link = document.createElement('a');
            link.href = url;
            link.download = 'extracted_slides.pdf';
            document.body.appendChild(link);
            link.click();
            link.remove();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
            responseArea.textContent = 'Success! Your PDF is downloading.';
        } else if (contentType === 'text/plain') {
            responseArea.textContent = await response.text();
        } else {
            responseArea.textContent = 'An unexpected error occurred.';
        }
    } catch {
        responseArea.textContent = 'Upload failed. Please check your connection and try again.';
    } finally {
        button.disabled = false;
        spinner.classList.add('hidden');
        form.removeAttribute('aria-busy');
    }
});
