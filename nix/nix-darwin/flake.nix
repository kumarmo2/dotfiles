{
  description = "Example nix-darwin system flake";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    nix-darwin.url = "github:nix-darwin/nix-darwin/master";
    nix-darwin.inputs.nixpkgs.follows = "nixpkgs";
    aerospace-swipe-nix = {
        url = "github:GustavoWidman/aerospace-swipe-nix";
        inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = inputs @{ self, nix-darwin, nixpkgs,... }:
  let
    getCommonPackages = import ../common-packages.nix;
    getWorkPackages = import ./work-packages.nix;
    configuration = { pkgs, ... }: {
      # List packages installed in system profile. To search by name, run:
      # $ nix-env -qaP | grep wget
      environment.systemPackages = getCommonPackages pkgs ++ getWorkPackages pkgs;

      # use touchId in terminal
      security.pam.services.sudo_local = {
          touchIdAuth = true;
          reattach = true; # [fixes touchId issue in tmux](https://github.com/nix-darwin/nix-darwin/blob/15abb8c98f336cd8bd840d71059adebabe60bf04/modules/security/pam.nix#L49)
      };
      system.primaryUser = "kumarmo2"; # for defaults to apply to certain user, we are setting the primaryUser.
      system.defaults = {
        dock.autohide = true;
        dock.mru-spaces = false;
        finder = {
            AppleShowAllExtensions = true;
            AppleShowAllFiles = true;
            FXRemoveOldTrashItems = true;
            QuitMenuItem = true;
            FXPreferredViewStyle = "clmv";
        };
        loginwindow.LoginwindowText = "kumarmo2";
        screencapture.location = "~/Pictures/screenshots";
        screensaver.askForPasswordDelay = 10;
      };

      # Necessary for using flakes on this system.
      nix.settings.experimental-features = "nix-command flakes";

      # Enable alternative shell support in nix-darwin.
      programs.fish = {
          enable = true;
          interactiveShellInit = ''
                if test "$PWD" = "/" -o "$PWD" = "/var/root"
                    cd $HOME
                end
            '';
      };
      environment.shells = [ pkgs.fish ];

      system.activationScripts.postActivation.text = ''
          dscl . -create /Users/kumarmo2 UserShell /run/current-system/sw/bin/fish

          sudo -u kumarmo2 defaults write com.apple.loginwindow TALLogoutSavesState -bool false
          sudo -u kumarmo2 defaults write com.apple.loginwindow LoginwindowLaunchesRelaunchApps -bool false
          sudo -u kumarmo2 defaults write NSGlobalDomain NSQuitAlwaysKeepsWindows -bool false
          '';

      nix.extraOptions = ''
          extra-platforms = x86_64-darwin aarch64-darwin
        '';

# Set Git commit hash for darwin-version.
      system.configurationRevision = self.rev or self.dirtyRev or null;

      # Used for backwards compatibility, please read the changelog before changing.
      # $ darwin-rebuild changelog
      system.stateVersion = 6;

      # The platform the configuration will be used on.
      nixpkgs.hostPlatform = "aarch64-darwin";
    };
  in
  {
    # Build darwin flake using:
    # $ darwin-rebuild build --flake .#kumarmo2
    darwinConfigurations."kumarmo2" = nix-darwin.lib.darwinSystem {
      specialArgs = { inherit inputs; };
      modules = [ configuration
      ./aerospace.nix
      ../modules/dev.nix
      ../modules/terminal.nix
      ../modules/gui-tools.nix
      ];
    };
  };
}
