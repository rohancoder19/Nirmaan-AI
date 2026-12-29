import cors from "cors";
import express, { Request, Response } from "express";
import { spawn, ChildProcess } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";

const app = express();
const PORT = Number(process.env.RUNNER_PORT || 8010);
const WORKSPACES_DIR = path.resolve(process.env.WORKSPACES_DIR || path.join(process.cwd(), "../../workspaces"));
const RUNNER_SECRET = process.env.RUNNER_SECRET || "";

app.use(cors());
app.use(express.json({ limit: "2mb" }));

interface ActiveServer {
  process: ChildProcess;
  port: number;
  command: string;
  logs: string[];
}

const activeServers = new Map<string, ActiveServer>();

function resolveWorkspace(projectSlug: string): string {
  const safeSlug = path.basename(projectSlug);
  const full = path.resolve(WORKSPACES_DIR, safeSlug);
  if (!full.startsWith(WORKSPACES_DIR)) {
    throw new Error("Invalid workspace path");
  }
  fs.mkdirSync(full, { recursive: true });
  return full;
}

function getFreePort(): Promise<number> {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.listen(0, "127.0.0.1", () => {
      const addr = server.address();
      if (addr && typeof addr === "object") {
        const port = addr.port;
        server.close(() => resolve(port));
      } else {
        reject(new Error("Unable to allocate port"));
      }
    });
    server.on("error", reject);
  });
}

function checkAuth(req: Request, res: Response): boolean {
  const isProd = process.env.NODE_ENV === "production" || process.env.APP_ENV === "production";
  if (!RUNNER_SECRET || RUNNER_SECRET === "change-this-runner-secret") {
    if (isProd) {
      res.status(503).json({ error: "RUNNER_SECRET must be configured in production" });
      return false;
    }
    return true;
  }
  const provided = req.header("x-runner-secret") || "";
  if (provided.length !== RUNNER_SECRET.length || provided !== RUNNER_SECRET) {
    res.status(401).json({ error: "Unauthorized runner request" });
    return false;
  }
  return true;
}

app.get("/health", (_req: Request, res: Response) => {
  res.json({
    status: "ok",
    service: "nirmaan-node-runner",
    active_servers: activeServers.size,
    workspaces_dir: WORKSPACES_DIR,
    node_version: process.version,
  });
});

app.post("/exec", (req: Request, res: Response) => {
  if (!checkAuth(req, res)) return;
  const { workspace, command, timeoutMs = 60000 } = req.body ?? {};
  if (!workspace || !command) {
    res.status(400).json({ error: "workspace and command are required" });
    return;
  }
  let cwd: string;
  try {
    cwd = resolveWorkspace(String(workspace));
  } catch (err) {
    res.status(400).json({ error: String(err) });
    return;
  }

  const child = spawn(String(command), { cwd, shell: true, env: { ...process.env, CI: "true" } });
  let stdout = "";
  let stderr = "";
  let finished = false;

  const timer = setTimeout(() => {
    if (!finished) {
      finished = true;
      child.kill("SIGTERM");
      res.json({ exitCode: 124, stdout, stderr: stderr + "\nTimed out", timedOut: true });
    }
  }, Number(timeoutMs));

  child.stdout.on("data", (d) => (stdout += d.toString()));
  child.stderr.on("data", (d) => (stderr += d.toString()));
  child.on("close", (code) => {
    clearTimeout(timer);
    if (!finished) {
      finished = true;
      res.json({ exitCode: code ?? 1, stdout: stdout.slice(-20000), stderr: stderr.slice(-20000), timedOut: false });
    }
  });
});

app.post("/servers/start", async (req: Request, res: Response) => {
  if (!checkAuth(req, res)) return;
  const { projectId, workspace, command } = req.body ?? {};
  if (!projectId || !workspace || !command) {
    res.status(400).json({ error: "projectId, workspace, and command are required" });
    return;
  }

  const existing = activeServers.get(String(projectId));
  if (existing) {
    existing.process.kill("SIGTERM");
    activeServers.delete(String(projectId));
  }

  const cwd = resolveWorkspace(String(workspace));
  const port = await getFreePort();
  const child = spawn(String(command), {
    cwd,
    shell: true,
    env: { ...process.env, PORT: String(port), HOST: "127.0.0.1" },
  });

  const entry: ActiveServer = { process: child, port, command: String(command), logs: [] };
  const pushLog = (chunk: Buffer) => {
    const lines = chunk.toString().split(/\r?\n/).filter(Boolean);
    entry.logs.push(...lines);
    if (entry.logs.length > 200) entry.logs.splice(0, entry.logs.length - 200);
  };
  child.stdout.on("data", pushLog);
  child.stderr.on("data", pushLog);
  activeServers.set(String(projectId), entry);

  res.json({ running: true, port, url: `http://127.0.0.1:${port}`, command });
});

app.post("/servers/stop", (req: Request, res: Response) => {
  if (!checkAuth(req, res)) return;
  const { projectId } = req.body ?? {};
  const entry = activeServers.get(String(projectId));
  if (entry) {
    entry.process.kill("SIGTERM");
    activeServers.delete(String(projectId));
  }
  res.json({ running: false });
});

app.get("/servers/:projectId", (req: Request, res: Response) => {
  const entry = activeServers.get(String(req.params.projectId));
  if (!entry) {
    res.json({ running: false });
    return;
  }
  res.json({
    running: entry.process.exitCode === null,
    port: entry.port,
    url: `http://127.0.0.1:${entry.port}`,
    logs: entry.logs.slice(-50),
  });
});

app.listen(PORT, "0.0.0.0", () => {
  console.log(`Nirmaan Node.js Runner listening on http://0.0.0.0:${PORT}`);
});
