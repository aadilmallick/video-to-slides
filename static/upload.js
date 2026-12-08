const form = document.getElementById('upload-form');
const input = document.getElementById('video');
const responseArea = document.getElementById('response-area');

function updateFileName() {
    const fileNameDiv = document.getElementById('file-name');
    fileNameDiv.textContent = input.files.length ? `Selected file: ${input.files[0].name}` : '';
    fileNameDiv.classList.toggle('hidden', input.files.length === 0);
}

input.addEventListener('change', updateFileName);

form.addEventListener('submit', async (event) => {
    event.preventDefault();
    const button = form.querySelector('button[type="submit"]');
    const spinner = document.getElementById('spinner');
    button.disabled = true;
    spinner.classList.remove('hidden');
    form.setAttribute('aria-busy', 'true');
    responseArea.textContent = 'Processing video…';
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
