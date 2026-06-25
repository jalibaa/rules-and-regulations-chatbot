import { useState } from "react";

export default function Chat() {
  const [message, setMessage] = useState("");

  return (
    <div style={{ padding: "20px" }}>
      <h1>College Rules Assistant</h1>

      <input
        type="text"
        placeholder="Ask a question..."
        value={message}
        onChange={(e) => setMessage(e.target.value)}
        style={{
          width: "300px",
          padding: "10px",
          marginTop: "10px"
        }}
      />

      <button
        style={{
          padding: "10px",
          marginLeft: "10px"
        }}
      >
        Send
      </button>
    </div>
  );
}
import { useState } from "react";

export default function Chat() {
  const [message, setMessage] = useState("");

  return (
    <div style={{ padding: "20px" }}>
      <h1>College Rules Assistant</h1>

      <input
        type="text"
        placeholder="Ask a question..."
        value={message}
        onChange={(e) => setMessage(e.target.value)}
      />

      <button style={{ marginLeft: "10px" }}>
        Send
      </button>
    </div>
  );
}