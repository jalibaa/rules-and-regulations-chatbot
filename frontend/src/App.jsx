import { useState, useEffect, useRef } from "react";
import api from "./services/api";
import "./App.css";

export default function App() {
  const [view, setView] = useState("chat");
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState([
    {
      sender: "bot",
      text: "👋 Welcome to NIT AI Assistant. Ask me anything about college regulations.",
    },
  ]);
  const [loading, setLoading] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [darkMode, setDarkMode] = useState(true);
  const [showScrollBtn, setShowScrollBtn] = useState(false);

  // Admin form state
  const [adminKey, setAdminKey] = useState("");
  const [docName, setDocName] = useState("");
  const [effectiveDate, setEffectiveDate] = useState("");
  const [version, setVersion] = useState("1.0");
  const [selectedFile, setSelectedFile] = useState(null);
  const [uploadStatus, setUploadStatus] = useState({ type: "", message: "" });
  const [uploading, setUploading] = useState(false);

  const suggestions = ["Admission", "Attendance", "Examination", "Internship"];
  const chatBottomRef = useRef(null);
  const chatBoxRef = useRef(null);

  // Auto scroll to bottom on new messages
  useEffect(() => {
    chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // Show/hide scroll-to-bottom button based on scroll position
  const handleScroll = () => {
    const box = chatBoxRef.current;
    if (!box) return;
    const distanceFromBottom = box.scrollHeight - box.scrollTop - box.clientHeight;
    setShowScrollBtn(distanceFromBottom > 150);
  };

  const scrollToBottom = () => {
    chatBottomRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  // Apply theme class to body
  useEffect(() => {
    document.body.className = darkMode ? "dark" : "light";
  }, [darkMode]);

  const fetchDocuments = async () => {
    try {
      const response = await api.get("/documents");
      setDocuments(response.data || []);
    } catch (error) {
      console.error("Failed to fetch documents", error);
    }
  };

  const fetchChatHistory = async () => {
    try {
      const response = await api.get("/chat/history");
      if (response.data && response.data.length > 0) {
        setMessages(response.data);
      }
    } catch (error) {
      console.error("Failed to fetch persistent chat history", error);
    }
  };

  useEffect(() => {
    fetchDocuments();
    fetchChatHistory();
  }, []);

  const sendMessage = async (customQuestion = null) => {
    const q = customQuestion || question;
    if (!q.trim()) return;

    setMessages((prev) => [
      ...prev,
      { sender: "user", text: q, time: new Date().toLocaleTimeString() },
    ]);
    setQuestion("");
    setLoading(true);

    try {
      const response = await api.post("/chat", { question: q });
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: response.data.answer,
          rule: response.data.rule_number,
          source: response.data.source_document,
          quoted: response.data.quoted_rule,
          time: new Date().toLocaleTimeString(),
        },
      ]);
    } catch (error) {
      setMessages((prev) => [
        ...prev,
        {
          sender: "bot",
          text: "⚠ Unable to connect to backend",
          time: new Date().toLocaleTimeString(),
        },
      ]);
    }
    setLoading(false);
  };

  const handleClearChat = async () => {
    if (!confirm("Are you sure you want to clear your local chat history database completely?")) return;
    try {
      await api.delete("/chat/history");
      setMessages([
        {
          sender: "bot",
          text: "👋 Welcome to NIT AI Assistant. Ask me anything about college regulations.",
        },
      ]);
    } catch (error) {
      console.error("Could not clear backend history cache:", error);
    }
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    if (!selectedFile || !docName || !effectiveDate || !adminKey) {
      setUploadStatus({ type: "error", message: "All fields are required!" });
      return;
    }

    const formData = new FormData();
    formData.append("file", selectedFile);
    formData.append("document_name", docName);
    formData.append("effective_date", effectiveDate);
    formData.append("version", version);

    setUploading(true);
    setUploadStatus({ type: "", message: "" });

    try {
      const response = await api.post("/upload-rule", formData, {
        headers: {
          "Content-Type": "multipart/form-data",
          "x-admin-key": adminKey,
        },
      });
      setUploadStatus({
        type: "success",
        message: `🎉 Successfully ingested "${response.data.document_name}"! Rules Ingested: ${response.data.rules_ingested}`,
      });
      setDocName("");
      setEffectiveDate("");
      setSelectedFile(null);
      setAdminKey("");
      setVersion("1.0");
      fetchDocuments();
    } catch (error) {
      const errorMsg = error.response?.data?.detail || "Upload failed.";
      setUploadStatus({ type: "error", message: `⚠ ${errorMsg}` });
    } finally {
      setUploading(false);
    }
  };

  const handleDeleteDocument = async (id) => {
    if (!adminKey) {
      alert("Please provide the admin key in the form above to delete rules.");
      return;
    }
    if (!confirm("Are you sure you want to deactivate this document?")) return;
    try {
      await api.delete(`/documents/${id}`, {
        headers: { "x-admin-key": adminKey },
      });
      alert("Document deleted successfully.");
      fetchDocuments();
    } catch (error) {
      alert(`Delete failed: ${error.response?.data?.detail || "Error occurred"}`);
    }
  };

  return (
    <div className={`app ${darkMode ? "dark" : "light"}`}>
      {/* SIDEBAR */}
      <aside className="sidebar">
        <h2>🎓 NIT AI</h2>

        <div className="menu">
          <button
            className={`menu-btn ${view === "chat" ? "active-btn" : ""}`}
            onClick={() => setView("chat")}
          >
            💬 Chat Assistant
          </button>
          <button
            className={`menu-btn ${view === "admin" ? "active-btn" : ""}`}
            onClick={() => setView("admin")}
          >
            🛠 Admin Panel
          </button>
          <button className="menu-btn" onClick={handleClearChat}>
            🔄 Clear Chat
          </button>
          <button className="menu-btn theme-btn" onClick={() => setDarkMode(!darkMode)}>
            {darkMode ? "☀️ Light Mode" : "🌙 Dark Mode"}
          </button>
        </div>

        <div className="stats">
          <h4>Project Stats</h4>
          <p>📄 Documents: {documents.length}</p>
          <p>🤖 AI Model: Llama3</p>
          <p>🔍 Search: ChromaDB</p>

          <h4 style={{ marginTop: "20px" }}>Technologies</h4>
          <p>⚛ React.js</p>
          <p>⚡ FastAPI</p>
          <p>🤖 Llama3</p>
          <p>🗄 ChromaDB</p>
        </div>
      </aside>

      {/* MAIN LAYOUT GATE */}
      {view === "chat" ? (
        <main className="chat-container">
          <div className="header">
            <h1>NIT College AI Assistant</h1>
            <p>AI-Powered Regulation & Policy Assistant</p>
            <div className="dashboard">
              <div className="card">
                <h3>📄 Documents</h3>
                <p>{documents.length}</p>
              </div>
              <div className="card">
                <h3>📚 Rules Indexed</h3>
                <p>Dynamic</p>
              </div>
              <div className="card">
                <h3>🤖 AI Model</h3>
                <p>Llama3</p>
              </div>
              <div className="card">
                <h3>⚡ Status</h3>
                <p>Online</p>
              </div>
            </div>
          </div>

          <div className="suggestions">
            {suggestions.map((item, index) => (
              <button key={index} onClick={() => sendMessage(item)}>
                {item}
              </button>
            ))}
          </div>

          {/* Chat box with scroll detection */}
          <div className="chat-box-wrapper">
            <div
              className="chat-box"
              ref={chatBoxRef}
              onScroll={handleScroll}
            >
              {messages.map((msg, i) => (
                <div key={i} className={`message ${msg.sender}`}>
                  <div className="bubble">
                    <div className="message-header">
                      {msg.sender === "user" ? "👤 You" : "🤖 NIT AI"}
                    </div>
                    <p>{msg.text}</p>
                    {msg.rule && (
                      <div className="meta">
                        <div>📖 Rule: {msg.rule}</div>
                        <div>📄 Source: {msg.source}</div>
                        {msg.quoted && (
                          <div className="quoted-rule">
                            <i>💬 "{msg.quoted}"</i>
                          </div>
                        )}
                      </div>
                    )}
                    <div className="timestamp">{msg.time}</div>
                  </div>
                </div>
              ))}

              {loading && (
                <div className="message bot">
                  <div className="bubble">🤖 Searching regulations...</div>
                </div>
              )}

              <div ref={chatBottomRef} />
            </div>

            {/* Scroll to bottom button */}
            {showScrollBtn && (
              <button className="scroll-to-bottom" onClick={scrollToBottom}>
                ↓
              </button>
            )}
          </div>

          <button
            className="demo-btn"
            onClick={() => sendMessage("What are the admission rules?")}
          >
            🚀 Demo Query
          </button>

          <div className="input-area">
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              placeholder="Ask about college rules..."
              onKeyDown={(e) => e.key === "Enter" && sendMessage()}
            />
            <button onClick={() => sendMessage()}>Send</button>
          </div>
        </main>
      ) : (
        <main className="admin-container">
          <div className="header">
            <h1>System Rule Management</h1>
            <p>Upload context documents & configurations directly into ChromaDB vector systems.</p>
          </div>

          <div className="admin-content">
            <form className="admin-card" onSubmit={handleUpload}>
              <h3>📥 Ingest New Regulation Document</h3>

              <div className="form-group">
                <label>Admin Access Key *</label>
                <input
                  type="password"
                  placeholder="Enter system ADMIN_API_KEY"
                  value={adminKey}
                  onChange={(e) => setAdminKey(e.target.value)}
                  required
                />
              </div>

              <div className="form-group">
                <label>Document Display Name *</label>
                <input
                  type="text"
                  placeholder="e.g., Ordinances and Regulations 2026"
                  value={docName}
                  onChange={(e) => setDocName(e.target.value)}
                  required
                />
              </div>

              <div className="form-row">
                <div className="form-group">
                  <label>Effective Date *</label>
                  <input
                    type="date"
                    value={effectiveDate}
                    onChange={(e) => setEffectiveDate(e.target.value)}
                    required
                  />
                </div>
                <div className="form-group">
                  <label>Version *</label>
                  <input
                    type="text"
                    placeholder="1.0"
                    value={version}
                    onChange={(e) => setVersion(e.target.value)}
                    required
                  />
                </div>
              </div>

              <div className="form-group">
                <label>Select Document (PDF format only) *</label>
                <input
                  type="file"
                  accept=".pdf"
                  onChange={(e) => setSelectedFile(e.target.files[0])}
                  required
                />
              </div>

              <button type="submit" className="upload-submit-btn" disabled={uploading}>
                {uploading ? "Parsing & Ingesting Rules..." : "🚀 Upload and Ingest"}
              </button>

              {uploadStatus.message && (
                <div className={`status-banner ${uploadStatus.type}`}>
                  {uploadStatus.message}
                </div>
              )}
            </form>

            <div className="admin-card">
              <h3>📚 Currently Active System Documents</h3>
              <div className="document-list">
                {documents.length === 0 ? (
                  <p style={{ opacity: 0.6 }}>No documents active in database.</p>
                ) : (
                  documents.map((doc) => (
                    <div key={doc.id} className="doc-item">
                      <div>
                        <strong>📄 {doc.document_name}</strong>
                        <div style={{ fontSize: "12px", opacity: 0.6 }}>
                          Version: {doc.version || "1.0"} | Active
                        </div>
                      </div>
                      <button
                        className="delete-btn"
                        onClick={() => handleDeleteDocument(doc.id)}
                      >
                        🗑 Deactivate
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>
          </div>
        </main>
      )}
    </div>
  );
}
