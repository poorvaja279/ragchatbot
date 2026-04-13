const BASE_URL = "http://localhost:8000";

// =======================
// TOKEN HANDLING
// =======================
function saveToken(token) {
    localStorage.setItem("token", token);
}

function getToken() {
    return localStorage.getItem("token");
}

function logout() {
    localStorage.removeItem("token");
    window.location.href = "login.html";
}

function goProfile() {
    window.location.href = "profile.html";
}

function goLogin() {
    window.location.href = "login.html";
}

function goSignup() {
    window.location.href = "signup.html";
}

// =======================
// AUTH
// =======================
async function login() {
    const email = document.getElementById("loginEmail").value;
    const password = document.getElementById("loginPassword").value;

    try {
        const res = await fetch(`${BASE_URL}/signin`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ email, password })
        });

        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || "Login failed");

        saveToken(data.access_token);
        window.location.href = "dashboard.html";

    } catch (err) {
        alert(err.message);
    }
}

async function signup() {
    const email = document.getElementById("signupEmail").value;
    const password = document.getElementById("signupPassword").value;

    try {
        const res = await fetch(`${BASE_URL}/signup`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ email, password })
        });

        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || "Signup failed");

        saveToken(data.access_token);
        window.location.href = "dashboard.html";

    } catch (err) {
        alert(err.message);
    }
}

// =======================
// PDF UPLOAD
// =======================
async function uploadPDF() {
    const file = document.getElementById("pdfFile").files[0];

    if (!file) {
        alert("Please select a PDF file");
        return;
    }

    const formData = new FormData();
    formData.append("file", file);

    try {
        const res = await fetch(`${BASE_URL}/upload-pdf/`, {
            method: "POST",
            headers: {
                "Authorization": "Bearer " + getToken()
            },
            body: formData
        });

        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || "Upload failed");

        alert(data.message);

    } catch (err) {
        alert(err.message);
    }
}

// =======================
// CHAT (QUERY)
// =======================
async function askQuestion() {
    const input = document.getElementById("question");
    const chatBox = document.getElementById("chatBox");

    const userText = input.value.trim();
    if (!userText) return;

    // USER MESSAGE
    const userMsg = document.createElement("div");
    userMsg.className = "message user";
    userMsg.innerText = userText;
    chatBox.appendChild(userMsg);

    input.value = "";

    // LOADING MESSAGE
    const loading = document.createElement("div");
    loading.className = "message bot";
    loading.innerText = "Thinking...";
    chatBox.appendChild(loading);

    chatBox.scrollTop = chatBox.scrollHeight;

    try {
        const res = await fetch(`${BASE_URL}/query/`, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "Authorization": "Bearer " + getToken()
            },
            body: JSON.stringify({
                question: userText,
                model: "qwen3:0.6b",
                top_k: 5
            })
        });

        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || "Query failed");

        loading.remove();

        const botMsg = document.createElement("div");
        botMsg.className = "message bot";

        // ✅ CLEAN FORMAT ANSWER
        let formattedAnswer = data.answer
            .replace(/\*\*/g, "")      // remove markdown **
            .replace(/\n/g, "<br>");  // convert new lines

        // ✅ SOURCES FORMAT
        let sourcesHTML = "";

        if (data.sources && data.sources.length > 0) {
            sourcesHTML += `
                <div style="margin-top:10px; font-size:13px; opacity:0.8;">
                <b>Sources:</b><br>
            `;

            data.sources.forEach(s => {
                sourcesHTML += `
                    📄 ${s.filename} (sim: ${s.similarity})<br>
                    ${s.preview}<br><br>
                `;
            });

            sourcesHTML += "</div>";
        }

        // ✅ FINAL RENDER
        botMsg.innerHTML = `
            <div style="line-height:1.6; font-size:15px;">
                ${formattedAnswer}
            </div>
            ${sourcesHTML}
        `;

        chatBox.appendChild(botMsg);
        chatBox.scrollTop = chatBox.scrollHeight;

    } catch (err) {
        loading.innerText = "Error: " + err.message;
    }
}

// =======================
// PROFILE
// =======================
async function loadProfile() {
    try {
        const res = await fetch(`${BASE_URL}/profile`, {
            headers: {
                "Authorization": "Bearer " + getToken()
            }
        });

        const data = await res.json();

        if (!res.ok) throw new Error(data.detail || "Failed to load profile");

        document.getElementById("userEmail").innerText = "Email: " + data.email;

    } catch (err) {
        alert(err.message);
    }
}

// =======================
// AUTO LOAD PROFILE PAGE
// =======================
if (window.location.pathname.includes("profile.html")) {
    loadProfile();
}