{ inputs, pkgs, ... }:
let
# Community flake pins source before macOS 26.3 stopped exposing all
# contacts through NSEvent. PR #29 uses raw MultitouchSupport frames.
# Remove this override after upstream merges/releases the fix.
aerospace-swipe = inputs.aerospace-swipe-nix.packages.${pkgs.system}.aerospace-swipe.overrideAttrs (_: {
    version = "pr-29";
    src = pkgs.fetchFromGitHub {
        owner = "acsandmann";
        repo = "aerospace-swipe";
        rev = "fecab07757d2e50345afeb361d16107444711a40";
        hash = "sha256-tLWN5NpbPgEviqXi3+1o1jmyWFFEfWITLvuHvV2l3XY=";
    };
});
in
{
    environment.systemPackages = with pkgs; [
        aerospace
            sketchybar
            sketchybar-app-font
    ] ++ [aerospace-swipe];

    launchd.user.agents.aerospace = {
        serviceConfig = {
            ProgramArguments = [ "${pkgs.aerospace}/Applications/AeroSpace.app/Contents/MacOS/AeroSpace" ];
            RunAtLoad = true;
            KeepAlive = true;
        };
    };

    launchd.user.agents.sketchybar = {
        serviceConfig = {
            ProgramArguments = [
                "${pkgs.sketchybar}/bin/sketchybar"
                    "--config"
                    "/Users/kumarmo2/dotfiles/sketchybar/sketchybar.conf"
            ];
            RunAtLoad = true;
            KeepAlive = true;
        };
    };

    launchd.user.agents.aerospace-swipe = {
        serviceConfig = {
            ProgramArguments = [ "${aerospace-swipe}/bin/aerospace-swipe" ];
            RunAtLoad = true;
            KeepAlive = true;
            LimitLoadToSessionType = "Aqua";
            StandardOutPath = "/tmp/aerospace-swipe.log";
            StandardErrorPath = "/tmp/aerospace-swipe.error.log";
        };
    };

    system.defaults.NSGlobalDomain._HIHideMenuBar = true;
}
