# Raptor Police z Blender Tools VI do VISE

[English](vehicle-addon.md) · Windows x64 · offline příběhový režim · 1.0.2.1

Cílem je přidat `fordraptor` jako samostatný vůz. **K exportu stačí scéna a Blender Tools VI.** Registrace nového auta přes běžné VISE zatím není ověřená.

## 1. Připrav scénu a složky

1. V Blenderu 4.5 LTS otevři **Edit → Preferences → Add-ons → Install from Disk** a vyber [ZIP Blender Tools VI 0.14.0](https://github.com/Nazzgy/Blender-Tools-VI/releases/download/v0.14.0/blender_tools_vi-0.14.0-with-names.zip). Zapni rozšíření.
2. Otevři [Raptor.blend](../samples/raptor/Raptor.blend) ze složky [samples/raptor](../samples/raptor/README.md). Scéna obsahuje všech 80 textur. Ulož si pracovní kopii a při úpravách zachovej samostatné pohyblivé díly, vazby na kosti, materiály a kolize. Změny tvaru promítni do všech čtyř úrovní detailu.
3. Pro porovnání si můžeš rozbalit [hotové tři ZFT](../samples/raptor/fordraptor-zft.zip) do samostatné složky.

## 2. Exportuj fordraptor

V Object Mode otevři **N → Blender Tools VI → Vehicle Export**. Nech zapnuté **Build without a template** a **Export authored rig and collision**. ID je `fordraptor`. Nastav pouze **New folder** na `D:\Cars\RaptorOut`. Složka `D:\Cars` musí existovat, `RaptorOut` vytvoří exportér.

Klikni na **Check Inputs → Export Vehicle**. V Text Editoru otevři **VI Export fordraptor** a ověř všechny tři výstupy s vloženými texturami.

```text
D:\Cars\RaptorOut\fordraptor_hi.zft
D:\Cars\RaptorOut\fordraptor_mid.zft
D:\Cars\RaptorOut\fordraptor.zft
```

## 3. Co ještě chybí k samostatnému autu

**ZFT zatím nech ve výstupní složce.** Pro tento export nemáme ověřenou instalační cestu v `mods`. Vehicle Forge používá vlastní kompilaci z GLB. K exportu z Blender Tools VI ho nepotřebuješ.

- Addon musí ještě připravit kompatibilní `fordraptor_vehicleinfostr.zmt` a identitu auta. Vlastní `fordraptor_handlinginfo.zmt` je volitelný.
- Při startu musí runner zpřístupnit zdroje, registrační data a seznam pro VISE. Soubor `addons.tsv` slouží nabídce. Ruční přidání řádku nezaregistruje auto ve hře.
- Po implementaci ověř **F4 / Insert → Vehicle Menu → Vehicle Spawner → Installed Add-ons → Check registration**. Teprve po `fordraptor registered` zkus **Spawn and enter**. Ověř jízdu, zatáčení, brzdění, vystoupení, opětovné nastoupení a současnou existenci jiného sériového auta.

## 4. Instalace běžného VISE pro kontrolu prostředí

Stáhni [VISE 1.0.1](https://github.com/letilav0/VISE/releases/tag/v1.0.1). Tímto krokem ověříš načtení pluginů. Raptor se zatím v nabídce neobjeví.

Rozbal celý `VISE-Runner-Bundle-1.0.1-windows-x64.zip` bokem. Spusť `Install-VISE.cmd`, vyber složku s EXE runneru a **VISE Menu**. Instalátor umístí potřebné soubory. Výběr důležitých cest vůči EXE vypadá takto.

```text
D:\Runners\VODKA\
  vodka.exe
  xinput1_4.dll
  vise.ini
  plugins\vise-menu.asi
  plugins\vise-vfs.asi
  vise.log
```

Pro `fordraptor` nech `mods\stream` beze změny. Soubor `vise.log` vznikne po spuštění. Hledej `matched target image: build='1.0.2.1'` a `loaded plugin 'vise-menu.asi'`.

**Handling Editor** pro úpravu jízdních vlastností je v [plánu RPF9 Exploreru](shared-workflow.md#explorer-modules). Verze 0.3.0 archivy pouze čte.

[Studio](https://github.com/zexrox/vehicle-forge/blob/08246b9cc8b062ef3d542cd7403f879e65134fc0/docs/QUICK_START.md) · [Workspace](https://github.com/zexrox/vehicle-forge/blob/08246b9cc8b062ef3d542cd7403f879e65134fc0/docs/WORKSPACE.md) · [VISE 1.0.1](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vehicle-addons.md) · [VFS](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vfs-modding-guide.md)
