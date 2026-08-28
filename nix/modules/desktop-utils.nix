{pkgs, ...}: {
    environment.systemPackages = with pkgs; [
        brightnessctl
        transmission_4-qt
    ];
 }
