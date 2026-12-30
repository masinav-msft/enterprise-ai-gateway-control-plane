# Tech Community blog: draft and publishing kit

| File | Use |
|---|---|
| `blog.md` | The blog post in Markdown, the source of truth for edits. |
| `blog.html` | A self-contained preview with the images embedded. Open it in Edge, select all, copy, and paste into the Tech Community editor. |
| `images/` | 12 PNGs, numbered in the order they appear in the post. Upload these if the editor drops pasted images. |
| `build_html.py` | Rebuilds `blog.html` after you edit `blog.md` (`python build_html.py`). |

## Publishing on Tech Community

1. Sign in at techcommunity.microsoft.com and open the blog you contribute to (for example, *Integrations on Azure* or *Azure Architecture*). Select **Start a blog post**.
2. Paste the title from the first heading, then paste the body from `blog.html`.
3. Check that every image has come across. For any that didn't, insert it from `images/`, keeping the numbered order.
4. If the editor strips the KQL block's formatting, reformat it with the editor's code-block button.
5. Add labels such as *Azure AI Gateway*, *Azure API Management*, *Microsoft Foundry*, *Microsoft Fabric*, *Agent 365*, *Microsoft Purview* and *MCP*.
6. Get your normal internal review before you publish.

## Before you publish, check

- Screenshots come from a sandbox tenant with synthetic data, and are cropped to remove portal headers that showed tenant, subscription and user names.
- Sandbox resource names and IDs are covered with grey boxes.
- The KQL block uses placeholder client IDs.
