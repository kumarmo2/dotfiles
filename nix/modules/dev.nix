{ pkgs, ...}: {
    environment.systemPackages = with pkgs; [
     git
     neovim
     nodejs
     go
     dotnet-sdk_10
     yarn
     zig
     zls
     lua-language-server
     luajit
     nixd
     kdePackages.qtdeclarative
    ];
}
