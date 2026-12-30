// Builds docs/Enterprise_AI_Gateway_POC_Readout.docx from the POC evidence. Run: node docs/build_readout.js
const fs = require("fs");
const path = require("path");
const { Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, Header, Footer, AlignmentType,
  LevelFormat, HeadingLevel, BorderStyle, WidthType, ShadingType, PageNumber, PageBreak, TableOfContents,
  TabStopType, TabStopPosition } = require("docx");

const ROOT = path.resolve(__dirname, "..");
const results = JSON.parse(fs.readFileSync(path.join(ROOT, "evidence", "test-results.json"), "utf8"));
const W = 9360;
const border = { style: BorderStyle.SINGLE, size: 1, color: "BFBFBF" };
const borders = { top: border, bottom: border, left: border, right: border };

const p = (text, opts = {}) => new Paragraph({ spacing: { after: 120 }, ...opts, children: [new TextRun({ text, ...(opts.run || {}) })] });
const h1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const h2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const bullet = (t, boldLead) => new Paragraph({ numbering: { reference: "bullets", level: 0 }, spacing: { after: 60 },
  children: boldLead ? [new TextRun({ text: boldLead, bold: true }), new TextRun(t)] : [new TextRun(t)] });

function table(headers, rows, widths) {
  const cell = (text, i, head, fill) => new TableCell({
    borders, width: { size: widths[i], type: WidthType.DXA }, margins: { top: 60, bottom: 60, left: 100, right: 100 },
    shading: { fill: head ? "1F3864" : (fill || "FFFFFF"), type: ShadingType.CLEAR },
    children: [new Paragraph({ children: [new TextRun({ text: String(text), bold: head, color: head ? "FFFFFF" : "000000", size: 18 })] })],
  });
  return new Table({
    width: { size: W, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true)) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, i, false,
        c === "PASS" ? "E2EFDA" : (c === "FAIL" || c === "Pending" ? "FCE4D6" : undefined))) }))],
  });
}

const pass = results.filter((r) => r.result === "PASS").length;
const byPoc = (poc) => results.filter((r) => r.poc === poc).sort((a, b) => a.id.localeCompare(b.id))
  .map((r) => [r.id, r.name, r.result]);

const children = [
  new Paragraph({ spacing: { before: 2400, after: 240 }, children: [new TextRun({ text: "Enterprise AI Gateway & Governance", bold: true, size: 52 })] }),
  new Paragraph({ spacing: { after: 240 }, children: [new TextRun({ text: "Four connected proofs of concept – readout and evidence summary", size: 32, color: "404040" })] }),
  p("Azure AI Gateway (GA) · Microsoft Foundry Agent Service · Fabric IQ · Foundry IQ · Microsoft Agent 365 / Entra Agent ID · Purview DSPM for AI"),
  p(`Status: ${pass} of ${results.length} automated acceptance tests passed. All business data is synthetic.`, { run: { bold: true } }),
  p("Planning baseline: December 2026. This document reports validated results and limitations; it is not a production commitment."),
  new Paragraph({ children: [new PageBreak()] }),
  new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  new Paragraph({ children: [new PageBreak()] }),

  h1("1. Executive summary"),
  p("Goal: let teams build with many models and agents while IT governs, observes and pays for AI usage in one place. The POC deployed a working control plane and tested it end to end."),
  bullet(" Azure AI Gateway enforced identity, model allow-listing, MCP tool allow/block lists, token and request limits and cost budgets for every routed call (POC 2: all tests passed).", "Runtime control works."),
  bullet(" A Foundry agent answered one business question with an exact Fabric IQ metric (run as the signed-in user) and cited Foundry IQ documents, flagged a contradicting estimate, and never invented numbers when a source was down (POC 4).", "Trustworthy answers."),
  bullet(" The agent's own Entra Agent ID appears automatically as the caller in gateway telemetry; a tool blocked at the gateway (the same control Agent 365 writes) was refused (POC 3).", "Governance and runtime connect."),
  bullet(" Per-call estimated cost and tokens were attributed to applications, teams and cost centers; a usage-spike alert fired (FinOps).", "Spend is visible."),
  bullet(" Custom “agents” built as plain app registrations are not Entra Agent IDs, so Agent 365 cannot list them – a likely cause of “missing agents” (POC 1).", "Inventory gaps explained."),

  h1("2. Answers to the validation questions"),
  table(["Question", "Answer"], [
    ["Can existing API Management serve as the AI Gateway?", "Yes for basic MCP governance on APIM v2, but the strategic target is Azure AI Gateway (former AI Gateway tier of APIM, now a standalone GA product). Keep APIM for classic APIs; migrate AI APIs with the provided migrate-apim tooling."],
    ["Can it govern model and MCP access?", "Yes – proven: alias allow-listing (unknown model 404), alias/MCP RBAC (403), token limits (429), cost budgets, tool allow/block lists, MCP rate limits, gateway-held backend credentials."],
    ["Can Claude-based apps route through it?", "Yes when the client lets you set the base URL and MCP URL (OpenAI-compatible and Anthropic Messages APIs, any MCP client). Traffic not pointed at the gateway is not intercepted. This POC used a Foundry GPT agent in place of Claude."],
    ["Can usage and cost be attributed to apps/teams?", "Yes – proven: caller claims on every log, trace and metric; per-call estimated cost; ownership register mapping to team and cost center. Estimates, not invoice reconciliation."],
    ["How does this complement Agent 365 and Purview?", "Agent 365/Entra Agent ID: inventory, owners, lifecycle, MCP tool policy. AI Gateway: runtime enforcement, telemetry and cost – and it enforces Agent 365 MCP block decisions natively. Purview DSPM for AI: data-security posture. Gateway cost metrics are not pushed into Agent 365 automatically."],
  ], [3200, 6160]),

  h1("3. Architecture"),
  p("Callers (business users, the Foundry agent, workload apps) authenticate with Entra ID to Azure AI Gateway. The gateway routes model calls to approved Foundry deployments (managed identity), and MCP calls to: an Azure Function exposed as an MCP tool (key held by the gateway), the Foundry IQ knowledge base (gateway managed identity), and the Fabric IQ / Power BI MCP server (Entra on-behalf-of the signed-in user so semantic-model row-level security applies). The gateway exports OpenTelemetry to Application Insights, Log Analytics and managed Prometheus. Agent 365 and Purview operate as management planes, not inline hops."),
  table(["Layer", "Deployed component"], [
    ["Gateway", "Azure AI Gateway: aliases chat (gpt-5-mini), chat-economy (gpt-5-nano), embeddings; MCP servers account-tools, foundry-iq, fabric-iq, learn"],
    ["Agent", "Foundry prompt agent “enterprise-knowledge-assistant”, published to Microsoft 365 (tenant scope, pending approval)"],
    ["Structured data", "Fabric lakehouse + Direct Lake semantic model “Enterprise Revenue Model” with measures and RLS role"],
    ["Documents", "Foundry IQ knowledge base enterprise-kb (11 approved documents); restricted index deliberately not attached"],
    ["Enterprise API", "VNet-integrated Flex Consumption Function with private endpoints and keyless storage"],
    ["Operations", "Application Insights, Log Analytics, Azure Monitor workspace, spike and denial alerts"],
  ], [2200, 7160]),

  h1("4. Results by POC"),
  h2("POC 1 – Agent inventory and governance"), table(["Test", "Description", "Result"], byPoc("POC1"), [900, 7260, 1200]),
  h2("POC 2 – AI Gateway enforcement and FinOps"), table(["Test", "Description", "Result"], byPoc("POC2"), [900, 7260, 1200]),
  h2("POC 3 – Connected agent and gateway"), table(["Test", "Description", "Result"], byPoc("POC3"), [900, 7260, 1200]),
  h2("POC 4 – Dual-source enterprise assistant"), table(["Test", "Description", "Result"], byPoc("POC4"), [900, 7260, 1200]),
  p("Open item: Purview Audit activation is pending tenant Exchange hydration; retry in Purview › DSPM for AI."),

  h1("5. Key platform findings"),
  bullet(" Since GA, one tenant consent lets Agent 365 discover gateway MCP servers and block servers or tools; the gateway enforces those decisions on every call.", "Agent 365 ⇄ AI Gateway is native for MCP governance."),
  bullet(" Foundry’s UserEntraToken works only for allow-listed Microsoft endpoints; for gateway-fronted tools use OAuth identity passthrough (implemented) or AgentOnBehalfOfUser (preview).", "Per-user tools behind the gateway need OAuth passthrough."),
  bullet(" Prompt-agent model calls are attributed to the project managed identity; tool calls to the agent’s own identity. Use one project per cost owner for model chargeback.", "Attribution granularity."),
  bullet(" App-only tokens cannot read Fabric IQ metrics through the on-behalf-of path – metrics always require a user context.", "OBO protects metrics."),
  bullet(" Storage public access forced off, regional AI Search capacity limits and enforced MFA all shaped the design; the IaC handles them.", "Enterprise policy realities."),
  bullet(" Redeploying the gateway must declare every managed identity; omitting the user-assigned identity broke the OBO path until fixed in IaC.", "IaC hygiene."),

  h1("6. Estimated run cost of the POC footprint"),
  table(["Component", "Basis", "Approx. per month"], [
    ["Azure AI Gateway", "Free up to 10k requests per subscription; $500 per gateway above (billing from 1 Jan 2027)", "$0 POC / $500 prod"],
    ["Foundry models", "Pay per token", "< $5 at POC volume"],
    ["Azure AI Search Basic", "1 search unit", "≈ $75"],
    ["Function Flex Consumption", "Per execution", "< $1"],
    ["Private endpoints (3)", "Per endpoint-hour", "≈ $22"],
    ["Monitoring", "Log/metric ingestion", "≈ $5–15"],
  ], [2600, 4760, 2000]),
  p("List-price estimates as of December 2026; verify with the Azure pricing calculator before quoting."),

  h1("7. Recommendation and next steps"),
  bullet(" Pilot Azure AI Gateway as the single model and MCP entry point for one business unit; keep APIM for non-AI APIs.", "1."),
  bullet(" Require agents to use Entra Agent IDs (Foundry/Agent 365) and the publish-and-approve flow; remediate app-registration agents.", "2."),
  bullet(" Grant the Agent 365 gateway consent and manage tool blocks from Agent 365 with static gateway allow-lists.", "3."),
  bullet(" Operate FinOps showback from gateway telemetry with per-identity token limits and budgets.", "4."),
  bullet(" Validate next: the actual Claude client configuration, Purview DSPM for AI reports, gateway private networking, multi-region resilience, and the interactive RLS test.", "5."),

  h1("8. Evidence index"),
  table(["Artifact", "Location"], [
    ["Test results (machine-readable)", "evidence/test-results.json, evidence/test-results.md"],
    ["Per-question traces with gateway request IDs", "evidence/traces/*.json"],
    ["Agent inventory and coverage matrix", "evidence/agent_inventory.csv, evidence/coverage_matrix.md"],
    ["FinOps showback", "evidence/finops-report.md"],
    ["Identity correlation and boundary matrix", "evidence/poc3-correlation.json"],
    ["Gateway configuration export (secrets redacted)", "evidence/gateway-config/"],
    ["IaC, scripts and runbook", "infra/, gateway/, scripts/, docs/runbook.md"],
  ], [4200, 5160]),
];

const doc = new Document({
  creator: "Platform AI Team",
  title: "Enterprise AI Gateway & Governance POC Readout",
  styles: {
    default: { document: { run: { font: "Arial", size: 21 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 32, bold: true, font: "Arial", color: "1F3864" }, paragraph: { spacing: { before: 360, after: 180 }, outlineLevel: 0 } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { size: 26, bold: true, font: "Arial", color: "2E75B6" }, paragraph: { spacing: { before: 240, after: 120 }, outlineLevel: 1 } },
    ],
  },
  numbering: { config: [{ reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
    style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] }] },
  sections: [{
    properties: { page: { size: { width: 12240, height: 15840 }, margin: { top: 1440, right: 1440, bottom: 1440, left: 1440 } } },
    headers: { default: new Header({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
      children: [new TextRun({ text: "Enterprise AI Gateway & Governance POC – synthetic data", size: 16, color: "7F7F7F" })] })] }) },
    footers: { default: new Footer({ children: [new Paragraph({ tabStops: [{ type: TabStopType.RIGHT, position: TabStopPosition.MAX }],
      children: [new TextRun({ text: "Readout – December 2026", size: 16, color: "7F7F7F" }),
        new TextRun({ children: ["\tPage ", PageNumber.CURRENT], size: 16, color: "7F7F7F" })] })] }) },
    children,
  }],
});

Packer.toBuffer(doc).then((buf) => {
  const out = path.join(__dirname, "Enterprise_AI_Gateway_POC_Readout.docx");
  fs.writeFileSync(out, buf);
  console.log("wrote", out);
});
