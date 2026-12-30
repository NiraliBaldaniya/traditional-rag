const messages = document.getElementById("messages");
const userInput = document.getElementById("userInput");
const pdfFile = document.getElementById("pdfFile");
const fileList = document.getElementById("fileList");
const sendButton = document.querySelector(".send-btn");

userInput.focus();

let sessionId = localStorage.getItem("rag_session_id");

if (!sessionId) {
    sessionId = crypto.randomUUID();
    localStorage.setItem("rag_session_id", sessionId);
}


function addMessage(text, sender) {

    const welcome = document.querySelector(".welcome");

    if (welcome) welcome.remove();

    const message = document.createElement("div");
    message.className = `message ${sender}`;
    message.textContent = text;

    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;

    return message;
}

async function askQuestion() {

    const question = userInput.value.trim();

    if (!question) return;

    addMessage(question, "user");

    userInput.value = "";
    sendButton.disabled = true;

    const loadingMessage = addMessage("Generating answer...", "bot");

    try {

        const response = await fetch("/ask", {

            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                question: question,
                session_id: sessionId
            })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Something went wrong");
        }

        renderAIResponse(data.answer, loadingMessage);


        if (data.sources && data.sources.length > 0) {

            const sourceMap = {};

            data.sources.forEach(source => {
                if (!sourceMap[source.source]) {
                    sourceMap[source.source] = new Set();
                }

                sourceMap[source.source].add(source.page);
            });

            const sourceText = Object.entries(sourceMap)
                .map(([filename, pages]) =>
                    `${filename} (Pages: ${[...pages].join(", ")})`
                )
                .join(" | ");

            addMessage(`📚 Sources: ${sourceText}`, "bot");
        }

    } catch (error) {

        loadingMessage.textContent = "Error: " + error.message;

    } finally {

        sendButton.disabled = false;
        userInput.focus();

    }
}


userInput.addEventListener("keydown", function (event) {

    if (event.key === "Enter") {
        askQuestion();
    }

});

async function loadDocuments() {

    try {
        const response = await fetch(`/documents?session_id=${encodeURIComponent(sessionId)}`);

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Could not load PDFs");
        }

        fileList.innerHTML = "";

        if (!data.files || data.files.length === 0) {

            fileList.innerHTML = "<p>No PDF uploaded</p>";
            return;
        }

        data.files.forEach(filename => {

            const fileItem = document.createElement("div");
            fileItem.className = "file-item";

            const name = document.createElement("span");
            name.className = "file-name";
            name.textContent = "📄 " + filename;

            const deleteButton = document.createElement("button");
            deleteButton.className = "delete-pdf-btn";
            deleteButton.textContent = "Delete";

            deleteButton.addEventListener("click", () => {
                deletePDF(filename, deleteButton);
            });

            fileItem.appendChild(name);
            fileItem.appendChild(deleteButton);

            fileList.appendChild(fileItem);

        });

    } catch (error) {
        fileList.textContent = "Error: " + error.message;
    }

}


pdfFile.addEventListener("change", async function () {

    if (!pdfFile.files.length) return;

    const file = pdfFile.files[0];
    const formData = new FormData();

    formData.append("file", file);
    formData.append("session_id", sessionId);

    fileList.textContent = "Uploading PDF...";

    try {

        const response = await fetch("/upload-pdf", {
            method: "POST",
            body: formData
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Upload failed");
        }

        await loadDocuments();

        alert("PDF uploaded successfully!");

    } catch (error) {
        fileList.textContent = "Upload failed: " + error.message;

    } finally {
        pdfFile.value = "";

    }
});


async function deletePDF(filename, button) {

    const confirmDelete = confirm(`Are you sure you want to delete ${filename}?`);

    if (!confirmDelete) return;

    button.disabled = true;
    button.textContent = "Deleting...";

    try {

        const response = await fetch(
            `/delete-pdf?filename=${encodeURIComponent(filename)}&session_id=${encodeURIComponent(sessionId)}`,
            {
                method: "DELETE"
            }
        );

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.detail || "Delete failed");
        }

        await loadDocuments();

        alert("PDF deleted successfully!");

    } catch (error) {

        alert("Error: " + error.message);
        button.disabled = false;
        button.textContent = "Delete";

    }

}


function clearChat() {

    messages.innerHTML = `
        <div class="welcome">
            <h1>Welcome to PDF RAG!</h1>
            <p>Upload a PDF and start asking questions.</p>
        </div>
    `;
}

loadDocuments();

marked.setOptions({
    gfm: true,
    breaks: true
});



function renderAIResponse(answer, messageElement) {

    const html = marked.parse(answer);

    messageElement.innerHTML = DOMPurify.sanitize(html);

    messageElement.querySelectorAll("pre code.language-html").forEach(block => {

        const htmlContent = block.textContent;

        const safeHTML = DOMPurify.sanitize(htmlContent);

        const container = document.createElement("div");
        container.innerHTML = safeHTML;

        block.parentElement.replaceWith(container);
    });

    messageElement.querySelectorAll("pre code").forEach(block => {
        hljs.highlightElement(block);
    });

    messages.scrollTop = messages.scrollHeight;
}
