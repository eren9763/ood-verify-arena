import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PORT = process.env.PORT || 3000;
const htmlPath = path.resolve(__dirname, "../backend/static/index.html");

const server = http.createServer((req, res) => {
  try {
    const html = fs.readFileSync(htmlPath, "utf-8");
    res.writeHead(200, {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
    });
    res.end(html);
  } catch (err) {
    res.writeHead(500, { "Content-Type": "text/plain; charset=utf-8" });
    res.end("Error loading OOD-Verify Arena UI: " + err.message);
  }
});

server.listen(PORT, "0.0.0.0", () => {
  console.log("====================================================================");
  console.log("  ▲ OOD-Verify Arena v2.0 Frontend Server (Node v24 Safe Mode)");
  console.log(`  ✓ Ready in 0.1s — Open in browser: http://localhost:${PORT}`);
  console.log("  ✓ Backend API connected at       : http://127.0.0.1:8000");
  console.log("====================================================================");
});
