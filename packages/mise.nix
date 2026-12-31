{
  lib,
  stdenvNoCC,
  fetchurl,
  installShellFiles,
}:
let
  version = "2026.12.22";
  builds = {
    aarch64-darwin = {
      name = "macos-arm64";
      hash = "sha256-Xwad6QB6u4MDCpBE4cXkIfxC4mCLfq1KYLdAmsNZgC0=";
    };
    x86_64-linux = {
      name = "linux-x64-musl";
      hash = "sha256-K3G6y5LF+STXpWyj7F4s93UdiRDqE//1g6SzcW1zInQ=";
    };
  };
  build = builds.${stdenvNoCC.hostPlatform.system};
in
# The nixpkgs build up to 2026.11.6 cannot verify the signatures of uv and pnpm, so it cannot install them.
stdenvNoCC.mkDerivation {
  pname = "mise";
  inherit version;

  src = fetchurl {
    url = "https://github.com/jdx/mise/releases/download/v${version}/mise-v${version}-${build.name}.tar.gz";
    inherit (build) hash;
  };

  nativeBuildInputs = [ installShellFiles ];
  dontStrip = true;

  installPhase = ''
    runHook preInstall
    install -Dm755 bin/mise $out/bin/mise
    installManPage man/man1/mise.1
    mkdir -p $out/lib/mise
    touch $out/lib/mise/.disable-self-update
    export HOME=$TMPDIR
    installShellCompletion --cmd mise --zsh <($out/bin/mise completion zsh)
    runHook postInstall
  '';

  meta = {
    description = "Development tools, environments and tasks";
    homepage = "https://mise.jdx.dev";
    license = lib.licenses.mit;
    mainProgram = "mise";
    platforms = lib.attrNames builds;
  };
}
