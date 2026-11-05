# Mermaid in Neovim

The diagram should render automatically in Kitty. Edit the source and leave
Insert mode to refresh it. With the cursor inside the Mermaid block, press
`Space m d` to open a larger preview in a new tab; `q` closes that preview.

```mermaid
flowchart TD
    A[Markdown source] --> B[Mermaid CLI]
    B --> C[PNG image]
    C --> D[Neovim inside Kitty]
```

The Mermaid source remains editable below the inline image.
