{
  description = "A very basic flake";

  inputs = {
    nixpkgs.url = "github:nixos/nixpkgs?ref=nixos-unstable";
    hyprland.url = "github:hyprwm/Hyprland";
    zenBrowser = {
      url = "github:youwen5/zen-browser-flake";
      inputs.nixpkgs.follows = "nixpkgs";
    };
    kmonad = {
        url = "github:kmonad/kmonad?dir=nix";
        inputs.nixpkgs.follows = "nixpkgs";
    };
    dms = {
      url = "github:AvengeMedia/DankMaterialShell";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { nixpkgs, kmonad, dms,  ... } @ inputs : {
    nixosConfigurations.nixos = nixpkgs.lib.nixosSystem {
	specialArgs = { inherit inputs; };
        modules = [
        ./configuration.nix
        dms.nixosModules.dank-material-shell
        kmonad.nixosModules.default
        ./modules/dev.nix
        ./modules/terminal.nix
        ./modules/desktop-utils.nix
        ];
    };  
  };
}

