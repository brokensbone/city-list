{
  description = "Places I like in Leeds, open and gone";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs =
    { nixpkgs, ... }:
    let
      systems = [
        "x86_64-linux"
        "aarch64-linux"
      ];
    in
    {
      packages = nixpkgs.lib.genAttrs systems (
        system:
        let
          pkgs = nixpkgs.legacyPackages.${system};
          # nixpkgs' default django is the LTS; the app is written against 6.
          python = pkgs.python313.override {
            self = python;
            packageOverrides = _: prev: { django = prev.django_6; };
          };
          env = python.withPackages (
            p: with p; [
              django
              gunicorn
              psycopg
              whitenoise
            ]
          );
          src = ./src;

          static = pkgs.runCommand "city-list-static" { } ''
            STATIC_ROOT=$out ${env}/bin/python ${src}/manage.py collectstatic --noinput
          '';

          api = pkgs.writeShellApplication {
            name = "city-list";
            text = ''
              export PYTHONPATH=${src}
              export STATIC_ROOT="''${STATIC_ROOT:-${static}}"
              exec ${env}/bin/python -m gunicorn city_list_project.wsgi \
                --bind "''${CITY_LIST_HOST:-127.0.0.1}:''${CITY_LIST_PORT:-8000}" \
                --workers 2 --access-logfile - "$@"
            '';
          };

          manage = pkgs.writeShellApplication {
            name = "city-list-manage";
            text = ''
              exec ${env}/bin/python ${src}/manage.py "$@"
            '';
          };
        in
        {
          inherit api manage static;
          default = api;
        }
      );
    };
}
