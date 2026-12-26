import { bindings, defineConfig } from "cf/config";
import * as entrypoint from "./src/index.ts" with { type: "cf-worker" };

export default defineConfig({
	worker: {
		name: "send-to-agent-inbox",
		compatibilityDate: "2026-12-26",
		compatibilityFlags: ["nodejs_compat"],
		entrypoint,
		observability: {
			enabled: true,
			logs: { enabled: true },
			// Keep traces disabled by default so personal Workers stay $0 even on paid plans
			traces: { enabled: false },
		},
		env: {
			DB: bindings.d1({ name: "send-to-agent-db" }),
			INGEST_TOKEN: bindings.secret(),
		},
	},
});
