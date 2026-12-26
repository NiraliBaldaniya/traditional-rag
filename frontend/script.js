
const messages = document.getElementById("messages");
const userInput = document.getElementById("userInput");
const pdfFile = document.getElementById("pdfFile");
const fileList = document.getElementById("fileList");

function addMessage(text, sender) {
    const welcome = document.querySelector(".welcome");
    if (welcome) welcome.remove();

    const message = document.createElement("div");
    message.className = `message ${sender}`;
    message.textContent = text;

    messages.appendChild(message);
    messages.scrollTop = messages.scrollHeight;
}

function sendMessage() {
    const question = userInput.value.trim();

    if (!question) return;

    addMessage(question, "user");

    // Temporary response until RAG backend is connected
    addMessage(
        "RAG backend is not connected yet. We will connect it later.",
        "bot"
    );

    userInput.value = "";
}

userInput.addEventListener("keydown", function(event) {
    if (event.key === "Enter") {
        sendMessage();
    }
});

pdfFile.addEventListener("change", function() {
    if (pdfFile.files.length > 0) {
        fileList.innerHTML = "";

        const file = document.createElement("p");
        file.textContent = "📄 " + pdfFile.files[0].name;

        fileList.appendChild(file);
    }
});

function clearChat() {
    messages.innerHTML = `
        <div class="welcome">
            <h1>Welcome to PDF RAG!</h1>
            <p>Upload a PDF and start asking questions.</p>
        </div>
    `;
}
