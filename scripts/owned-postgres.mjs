import { resolve } from "node:path";
import { stat } from "node:fs/promises";
import { prepareEmbeddedPostgresNativeRuntime, ensurePostgresDatabase } from "@paperclipai/db";
import postgres from "postgres";

const [command, dir, rawPort] = process.argv.slice(2);
const port = Number(rawPort);
if (!Number.isInteger(port) || port < 1 || port > 65535) process.exit(2);
if (command === "init") {
  await prepareEmbeddedPostgresNativeRuntime();
  const { default: EmbeddedPostgres } = await import("embedded-postgres");
  const pg = new EmbeddedPostgres({
    databaseDir: dir, user: "paperclip", password: "paperclip", port, persistent: true,
    initdbFlags: ["--encoding=UTF8", "--locale=C", "--lc-messages=C"],
  });
  await pg.initialise();
} else if (command === "ensure-db" || command === "check-dir") {
  const url = new URL("postgres://paperclip:paperclip@127.0.0.1/postgres");
  url.port = String(port);
  const sql = postgres(url.toString(), { max: 1, connect_timeout: 3, prepare: false });
  try {
    const [{ actual }] = await sql`SELECT current_setting('data_directory') AS actual`;
    const a = resolve(actual);
    const b = resolve(dir);
    if (a.toLowerCase() !== b.toLowerCase()) {
      // Only check same-file aliases for local drive paths. Never follow a remote path from SQL.
      if (!/^[a-z]:[\\/]/i.test(a) || !/^[a-z]:[\\/]/i.test(b)) throw new Error("nonlocal database path");
      const [sa, sb] = await Promise.all([stat(a, { bigint: true }), stat(b, { bigint: true })]);
      if (!sa.ino || sa.ino !== sb.ino || sa.dev !== sb.dev) throw new Error("database path mismatch");
    }
    if (command === "ensure-db") await ensurePostgresDatabase(url.toString(), "paperclip");
  } finally {
    await sql.end({ timeout: 3 });
  }
} else process.exit(2);
