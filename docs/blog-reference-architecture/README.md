# Tech Community blog: reference architecture (for publishing to a public audience)

This is a public-facing, architecture-first post. It has no POC numbering and no customer or POC-specific claims. A companion post, `../blog/`, is the hands-on validation story.

| File | Use |
|---|---|
| `blog.md` | The source of truth; make edits here. |
| `blog.html` | A self-contained preview with the images embedded. Open it in Edge, select all, copy, and paste into the Tech Community editor. |
| `images/` | 7 PNGs in the order they appear. Upload these if pasted images are dropped. `01-reference-architecture.png` is the hero diagram. |
| `build_html.py` | Rebuilds `blog.html` after you edit (`python build_html.py`). |

The diagram's editable source is `../architecture-diagram/reference_architecture.html`. Re-render it with `python ../architecture-diagram/render.py`, then copy `Enterprise_AI_Control_Plane_Reference_Architecture_1x.png` to `images/01-reference-architecture.png`. A 4800×3000 version and a PDF are also in that folder for slides.

## Before you publish

- Every feature status is labelled **GA** or **preview** as of December 2026, sourced from the AI Gateway GA announcement, the Agent 365 GA and Ignite 2026 posts, and Microsoft Learn. Re-check the status table if you publish later.
- The screenshots come from a sandbox implementation with synthetic data. Sandbox resource names and IDs are covered with grey boxes.
- Suggested labels: Azure AI Gateway, Azure API Management, Microsoft Foundry, Microsoft Fabric, Microsoft Agent 365, Microsoft Purview, MCP, Architecture.
- Get your usual internal review before you publish.
