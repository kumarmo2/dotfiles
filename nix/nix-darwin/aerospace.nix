{ pkgs, ... }:
{
  environment.systemPackages = [
    pkgs.aerospace
    pkgs.sketchybar
    pkgs.sketchybar-app-font
  ];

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

  system.defaults.NSGlobalDomain._HIHideMenuBar = true;
}
