# Jak vytvořit mapu rozbití skla v Blender Tools VI

[English](shatter-maps.md) · [Návod k Raptoru](addon-auto-cs.md)

**Vymodeluj tabuli a přiřaď jí kost, materiál a kolizi. Mapu vytvoří exportér.** Vlastní obrázek prasklin do Blenderu nahrávat nemusíš. Shatter mapa je malá osmibitová maska, která popisuje obrys skla a přechod od okraje do středu. Konkrétní praskliny a otvor po zásahu se objeví až ve hře.

Postup platí pro vývojovou verzi doplňku a vlastní export bez šablony. Ve starším vydání mohou některé volby chybět.

## Příklad levého předního okna

![Maska levého předního skla a graf hodnot v řádku 13](images/shatter-map-window-lf.svg)

Mapa `window_lf` pochází přímo z `fordraptor_hi.zft`. Ve v14 i v15 je stejná. Vlevo vidíš všech **37 × 26 bodů**. Oranžová čára označuje řádek, jehož hodnoty jsou vpravo. Na začátku řádku jsou hodnoty 0, 27, 56, 93. Od sloupce 9 do 30 je hodnota 255. U pravého okraje znovu klesne na 0.

| Hodnota | Co v masce znamená |
|---|---|
| 0, černá | Prostor mimo tabuli nebo otvor v jejím obrysu |
| 1 až 254, šedá | Přechod u okraje skla |
| 255, bílá | Vnitřek tabule dostatečně daleko od okraje |

Odstín šedé neudává počet zásahů, které sklo vydrží. Praskliny ani místo dopadu do této mapy nekresli.

## Postup v Blenderu

**Než začneš**, otevři v Object Mode **N → Blender Tools VI → Vehicle Export**. Zapni **Build without a template** a **Export authored rig and collision**. Vyber armaturu vozidla a kolekci kolizí. Díky tomu se v panelu kostry zobrazí výběr kostí i ovládání kolizí.

1. **Odděl sklo od dveří.** Pokud je součástí jednoho objektu, přejdi do Edit Mode, vyber jen plochy tabule a stiskni **P → Selection**. Rám, gumové těsnění a plech nech na dveřích. Totéž udělej pro High, Mid, Low a Base. Zkontroluj normály i orientaci vnějších a vnitřních ploch.
2. **Připrav vlastní kost.** Pro levé přední okno použij `window_lf` pod `door_dside_f`. V Object Mode vyber viditelné sklo a otevři **N → Blender Tools VI → Vehicle Rig & Collision**. Nastav **Rigid bone → window_lf**. Zopakuj ve všech LOD. Samotné pojmenování objektu nestačí.
3. **Nastav viditelný materiál.** V **Vehicle Shaders** zvol **Window glass** a pro postup z Raptoru zapni **Use shared damage textures**. Každá tabule musí mít v každém LOD právě jeden materiál tohoto typu. Více tabulí může používat tentýž materiál. Tato volba přidává odkazy na společné textury hry a u podporovaných oken nastavuje barevné kanály vrcholů podle tabule a orientace plochy.
4. **Vytvoř kolizi.** V **Vehicle Rig & Collision** přidej **Box** do kolekce kolizí. Natoč ho podle skla a zkontroluj jeho polohu z boku i shora. Box má zakrývat sklo bez přesahu hluboko do kabiny. Na kolizním objektu nastav stejnou **Rigid bone**, **Collision surface → Side glass** a zapni **Triangulate collision box**. Použij jeden box na tabuli, s tloušťkou přes 2 mm. Doplněk z jeho lokálních rozměrů vytvoří 8 vrcholů a 12 trojúhelníků. Ruční triangulace viditelného skla tuto volbu nenahradí.
5. **Zapni generování.** V **Vehicle Export** zvol **Generate window shatter maps**. Volba **Body deformation grid** ovládá deformaci karoserie samostatně.
6. **Exportuj.** Zadej novou výstupní složku v již existující nadřazené složce. Spusť **Check Inputs** a potom **Export Vehicle**. První tlačítko kontroluje vstupy. Teprve export vytvoří masky, uloží je do ZFT a znovu načte.

### Nastavení šesti skel Raptoru

Levá a pravá strana jsou ve směru jízdy. Model má předek v ose +Y. Čísla ve sloupci `COLOR0.R` zapisuje doplněk při zapnutých mapách a sdílených texturách. Nezadávej je do pole **Surface ID** pro lak.

| Tabule | Rigid bone | Nadřazená kost v Raptoru | Collision surface | COLOR0.R |
|---|---|---|---|---:|
| Čelní | `windscreen` | `chassis` | Windscreen | 93 |
| Zadní pevná | `windscreen_r` | `chassis` | Side glass | 97 |
| Levá přední | `window_lf` | `door_dside_f` | Side glass | 101 |
| Levá zadní | `window_lr` | `door_dside_r` | Side glass | 103 |
| Pravá přední | `window_rf` | `door_pside_f` | Side glass | 105 |
| Pravá zadní | `window_rr` | `door_pside_r` | Side glass | 107 |

**Důležité pro vlastní auto.** V testovací registraci Raptoru má každé z šesti čísel odpovídající povrch ve `fordraptor_vehicleinfostr.zmt`. Blender zapisuje ZFT. Příprava a registrace této tabulky probíhá mimo doplněk. Pouhá výměna ZFT ve starém profilu může ponechat sklu původní povrch laku.

## Co přesně exportér počítá

1. Z poloh rohů trojúhelníků viditelného skla v klidové poloze odhadne rovinu. Promítne do ní všechny trojúhelníky. Šířka i výška promítnutého skla musí být větší než 1 cm. Výpočet obrysu vychází z geometrie, UV mapu pro textury přitom nemění.
2. Pro každý rozměr použije `max(3, ceil(rozměr v metrech × 40) + 1)`. Například šířka 0,90 m dá 37 bodů. Každá osa může mít nejvýše 255 bodů. Téměř vodorovné tabule, třeba střešní okno, současná projekce nepodporuje.
3. Každý bod pokryje mřížkou 3 × 3 vzorků. Spojí překrývající se trojúhelníky, takže jejich společné hrany netvoří praskliny. Ze vzdálenosti od vnějšího okraje nebo otvoru vypočítá hodnotu `round(min(255, vzdálenost v pixelech × 54))`. Hustota 40 a násobek 54 jsou pracovní hodnoty tohoto exportéru.
4. Masku zabalí po řádcích. Každý řádek má 16bitový offset a jeden nebo dva úseky hodnot. Vnější nuly se vynechají. Mezera mezi dvěma úseky se při načtení vyplní hodnotou 255. Ukázková maska má 962 vzorků a zabírá **561 bajtů** bez hlavičky a zarovnání.
5. V každém ZFT uloží adresář `HWGV`. Každý záznam `CWGV` obsahuje projekční matici, index kolizního dílu, index vykreslované geometrie, rozměry a délku dat. Za 112bajtovou hlavičkou následuje maska. Samostatný PNG nebo ZTD pro masku nevzniká.

## Jak ověřit výsledek

V Blenderu otevři **Text Editor → VI Export fordraptor** a najdi `windows`. U jiného auta se název textu řídí jeho ID. U Raptoru očekávej šest záznamů v každém ze tří souborů.

| Soubor | Zdroj tvaru masky |
|---|---|
| `fordraptor_hi.zft` | High |
| `fordraptor_mid.zft` | Mid. Exportér kontroluje přiřazení skla také v Low. |
| `fordraptor.zft` | Base |

U každé tabule zkontroluj `bone`, `child`, `geometry`, `width`, `height` a `bytes`. Čísla dílu a geometrie se při změně pořadí objektů mohou posunout. Nepřepisuj je podle cizího modelu.

| Problém | Co zkontrolovat |
|---|---|
| Chybí volba triangulace | Vyber kolizní Box v kolekci kolizí a nastav podporovanou kost. Ověř verzi doplňku. |
| Chyba `expected one glass material` | Zkontroluj zvlášť každý LOD. Vyhledej chybějící tabuli, druhý materiál nebo vazbu na kost dveří. |
| Chyba `glass must fit in the first model` | Zjednoduš tabuli nebo rozděl ostatní díly tak, aby se tabule vešla do jedné geometrie v prvním modelu. Její index musí být menší než 255. |
| Mapa existuje, sklo ve hře nereaguje | Zkontroluj polohu a typ kolize, překrytí plechem, kost, materiál skla, odkazy na textury a tabulku povrchů vozidla. Každou tabuli zkoušej na nepoškozeném autě. |

## Výsledky herního testu Raptoru Police

V15 používá stejné masky všech šesti oken jako v14. U zbývajících čtyř skel se změnil zápis kolize z jednoduchého boxu na pevný box z trojúhelníků. Rozměry a velikosti zabalených masek v tabulce pocházejí ze souboru **High**. U vlastního auta nech rozměry vypočítat podle jeho skel.

| Tabule | Maska | Data | Výsledek ve v15 |
|---|---:|---:|---|
| Levá přední | 37 × 26 | 561 B | Po zásahu se rozbila |
| Levá zadní | 33 × 22 | 468 B | Po zásahu se rozbila |
| Pravá přední | 37 × 25 | 555 B | Po zásahu se rozbila |
| Pravá zadní | 33 × 22 | 468 B | Po zásahu se rozbila |
| Zadní pevná | 65 × 19 | 672 B | Po zásahu se rozbila |
| Čelní | 69 × 40 | 1 280 B | Nejdřív se objevily díry po kulkách, pak celé sklo zmizelo |

Už ve v13 měla obě levá okna trojúhelníkovou kolizi, ale na zásahy nereagovala. Rozbila se až ve v14 po úpravě barevných kanálů vrcholů, přiřazení povrchů a odkazů na sdílené textury. Tyto změny se zkoušely společně, takže vliv každé z nich zvlášť zatím neznáme.

**Co zbývá vyřešit.** Příčinu zmizení čelního skla zatím neznáme. Kolize čelního i zadního skla se při deformaci karoserie stále neohýbají. Na plechu dveří ani ve v15 nezůstávaly viditelné stopy po kulkách. Shatter mapy se týkají pouze skel.

Kód a testy najdeš v [projekci a vazbách](../blender_tools_vi/vehicle_windows.py), [výpočtu a balení masky](../blender_tools_vi/vehicle_shatter.py), [kanálech vrcholů](../blender_tools_vi/vehicle_window_colors.py) a [testech exportu oken](../tests/test_vehicle_windows.py).
