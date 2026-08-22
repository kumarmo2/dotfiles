{pkgs, ...}: {
    environment.systemPackages = with pkgs; [
        kitty
        tmux
        fd
        starship
        fastfetch
        trash-cli
        zoxide
        vim # Do not forget to add an editor to edit configuration.nix! The Nano editor is also installed by default.
        tealdeer
        tmuxifier
        eza
        lazygit
        fish
        btop
        fzf
        ripgrep
        jq
        delta
        bash
    ];
}
