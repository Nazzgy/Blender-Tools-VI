# Raptor Police z Blender Tools VI do VISE

[English](vehicle-addon.md) · Windows x64 · offline příběhový režim · 1.0.2.1

**Raptor Police v13 funguje jako samostatný vůz v testovacím profilu Raptor-01.** VISE načítá devět souborů a místní spouštěč zajišťuje registraci ID `fordraptor`. Profil nepoužívá Vehicle Forge ani `addons.tsv`.

**Veřejný vzorek na GitHubu je starší než v13.** Obsahuje scénu a tři ukázkové ZFT. Samotné VISE s tímto ZIPem nové auto nezaregistruje. Kroky 1 a 2 ukazují export modelu bez šablony. Pokud už máš připravený profil v13, přejdi ke kroku 5.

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

## 3. Kam patří soubory v profilu v13

Před změnami ukonči hru. Na čisté instalaci stáhni [VISE 1.0.1](https://github.com/letilav0/VISE/releases/tag/v1.0.1), rozbal `VISE-Runner-Bundle-1.0.1-windows-x64.zip` a spusť `Install-VISE.cmd`. Vyber složku s aktivním `vodka.exe`. Tento krok připraví VISE. V hotovém profilu ho neopakuj.

Níže jsou důležité cesty v testovací instalaci. V13 používá export `Standalone-19` a balíček `Independent-15`. Obsah jeho složky `addon` patří přímo do `bin\mods\stream\fordraptor\addon\`. Složku `addon` nevnořuj dvakrát.

```text
Trials\Raptor-01\
  bin\
    vodka.exe
    xinput1_4.dll
    vise_core.dll
    vise.ini
    vise-vfs.ini
    profiles\1.0.2.1.json
    profiles\natives.1.0.2.1.json
    plugins\vise-vfs.asi
    ViceHook.dll
    plugins\Kerosene.asi
    plugins\RaptorPolice.asi
    mods\stream\fordraptor\addon\
      fordraptor.zft
      fordraptor_mid.zft
      fordraptor_hi.zft
      fordraptor_vehicleinfostr.zmt
      fordraptor_handlinginfo.zmt
      fordraptor_hullinfo.zmt
      fordraptor_interior_bounds.zmt
      fordraptor_batchlod.zdr
      fordraptor_pickup_batchlod.zdr
    overlay\
  game\data.rpf
```

Tři ZFT obsahují model, kolize a textury. Místní nástroj při sestavení balíčku doplní čtyři ZMT a dva ZDR. Do streamu nepatří scéna Blenderu, staré verze souborů, skripty ani `report.json`.

V profilu v13 má `bin\vise-vfs.ini` toto nastavení pro [VISE VFS](https://github.com/letilav0/VISE/blob/v1.0.1/docs/vfs-modding-guide.md).

```ini
[vfs]
enabled = true
mods_dir = mods
enable_stream_overrides = true
stream_dir = mods/stream
log_first_hits = true
allow_rpf_overrides = false
```

## 4. Jak hra pozná nové ID

Místní spouštěč nastavuje `BTVI_OVERLAY` na `bin\overlay`. Ten obsahuje 81 souborů pro čtyři tabulky hry 1.0.2.1. Jde o `data/vehiclehandling`, `vehicles_cars_pickup`, `vehiclecontent` a `lights_and_vehicleinfo`. Tato podpora je součástí konkrétního runneru. Běžné `vise-vfs.ini` ji nenastaví.

Profil navíc používá vlastní kopii `game\data.rpf` s upravenou stránkou handlingu. `header\handling.page.zlib` je vstup pro sestavení této kopie. Nedávej ho do streamu a nepřepisuj jím původní archiv. **Veřejný ZIP neobsahuje registrační data, upravený runner ani soukromou kopii herních dat.**

Po změně modelu exportuj všechny tři ZFT do nové složky. Pro tento profil je nutné znovu sestavit celý balíček a aktualizovat kontrolní součty v `report.json`. Pokud jen přepíšeš ZFT, spouštěč odmítne nesoulad. Nové ID vyžaduje i novou registraci.

## 5. Jak ověřit a spustit připravený profil

1. Při vypnuté hře otevři PowerShell v kořenové složce testovací instalace, vedle `Trials`. Spusť `.\Play-Raptor-Police.cmd --check`. Očekávej `Trial verified` a cesty pod `Trials\Raptor-01`. Spouštěč potřebuje místní Python a `trial_start.py`. Samotné CMD na jiném počítači nestačí.
2. Spusť `.\Play-Raptor-Police.cmd` a načti testovací uloženou hru. Profil `Play-Vodka-Mods.cmd` Raptor neobsahuje.
3. V Kerosene zadej `fordraptor`, případně zůstaň přibližně 70 sekund pěšky. Pomocný plugin `RaptorPolice.asi` zajistí automatický přesun k autu. Pokud už v něm sedíš, druhé auto nevytvoří.
4. V `Trials\Raptor-01\bin\vise.log` ověř `initial stream scan: 9 stream asset(s)` a devět záznamů `stream:registered_addon` pro `fordraptor`. Pokud se auto neobjeví, zkontroluj také profil a registraci z kroku 4.

U v13 log potvrdil načtení devíti souborů a obsazení ručně vyvolaného Raptoru. Chování skla a poškození vyžaduje samostatné testování.
