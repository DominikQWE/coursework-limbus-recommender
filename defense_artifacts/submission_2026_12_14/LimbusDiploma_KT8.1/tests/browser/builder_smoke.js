(() => {
    const get = id => document.getElementById(id);
    const wait = async (predicate, label) => {
        for (let attempt = 0; attempt < 200; attempt++) {
            if (predicate()) return;
            await new Promise(resolve => setTimeout(resolve, 80));
        }
        throw new Error(`${label}: ${get("status").textContent}`);
    };
    const click = id => get(id).click();
    const assert = (condition, label) => { if (!condition) throw new Error(label); };

    window.builderSmoke = {
        async roster() {
            await wait(() => document.querySelectorAll("#active-roster article.member").length === 7, "Active roster");
            const active = document.querySelectorAll("#active-roster article.member");
            const support = document.querySelectorAll("#support-roster article.member");
            assert(support.length === 5, "Five support cards");
            assert(new Set([...active, ...support].map(card => card.dataset.identity)).size === 12, "Unique Identity cards");
            for (const card of [...active, ...support]) {
                const image = card.querySelector(".portrait img");
                assert(card.querySelector(".portrait b").textContent.trim(), "Labeled image fallback");
                assert(card.querySelector(".entity-badge").textContent === "Identity", "Separate Identity badge");
                assert(!image || (image.getAttribute("src").startsWith("/builder/portraits/")
                    && (!image.complete || image.naturalWidth > 0)), "Approved local image or fallback");
            }
            assert(active[0].querySelectorAll(".skill-chip:not(.defense-chip)").length === 3, "S1/S2/S3 on active card");
            assert(active[0].querySelector(".defense-chip .attack-chip"), "Defense visible on active card");
            assert(active[0].querySelector(".sin-icon") && active[0].querySelector(".attack-chip"), "Skill affinity and attack visuals");
            const evidence = get("active-roster").querySelector("details");
            assert(!evidence.open && evidence.querySelector("summary").textContent.includes("Частина даних"), "Collapsed data quality");
            assert(["Confirmed", "Candidate", "Unknown"].every(label => evidence.textContent.includes(label)), "Evidence labels");
            return {active: active.length, support: support.length, portraits: document.querySelectorAll(".member .portrait img").length};
        },
        async visuals(panel) {
            const selector = panel === "ego" ? "#ego-cards .ego-card .portrait" : "#view-roster .member .portrait";
            const plates = [...document.querySelectorAll(selector)];
            assert(plates.length > 0, `Cards in ${panel}`);
            const withArt = plates.filter(plate => plate.querySelector("img"));
            assert(panel === "ego" ? withArt.length > 0 : withArt.length === plates.length, "Expected local portraits");
            assert(plates.every(plate => plate.querySelector(".portrait-label b")), "Fallback keeps the owner visible");
            for (const plate of withArt) plate.querySelector("img").loading = "eager";
            await wait(() => withArt.every(plate => plate.classList.contains("has-image") && plate.querySelector("img").naturalWidth > 0), "Local portrait images load");
            const icons = [...document.querySelectorAll(panel === "ego" ? "#ego-cards .cost-grid .game-icon" : "#view-roster .game-icon")];
            assert(icons.some(icon => icon.querySelector("img")), "Local game icons present");
            await wait(() => icons.filter(icon => icon.querySelector("img")).every(icon => icon.classList.contains("loaded")), "Local icon images load");
            return {panel, portraits: withArt.length, cards: plates.length, icons: icons.filter(icon => icon.classList.contains("loaded")).length};
        },
        async layout(expected) {
            await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
            const width = document.documentElement.scrollWidth;
            assert(innerWidth === expected && width <= expected, `Viewport ${expected} overflowed to ${width}`);
            assert(get("active-roster").getBoundingClientRect().width > 0, "Roster visible");
            return {viewport: expected, documentWidth: width};
        },
        async details() {
            document.querySelector("#active-roster .description-button").click();
            await wait(() => get("identity-dialog").open && get("identity-skills")?.querySelectorAll("article").length >= 4, "Identity drawer and defense skills");
            assert(get("identity-skills").textContent.includes("Draw of the Sword"), "Actual skill name");
            const field = get("identity-skills").querySelector(".stat-box");
            assert(field && !field.closest("details").open && !field.checkVisibility(), "Raw fields hidden by default");
            const passives = get("identity-passives");
            assert(passives.textContent.includes("Combat Passive") && !passives.textContent.includes("Support Passive"),
                "Active drawer shows Combat Passive only");
            assert(get("identity-ego").querySelector("details"), "Related E.G.O.");
            assert(get("identity-recommendation").textContent.includes("Poise Count"), "Poise contribution in Identity drawer");
            get("identity-skills").querySelector("details").open = true;
            assert(get("identity-skills").querySelector("details .stat-box").getClientRects().length > 0, "Skill evidence opens");
            get("identity-skills").querySelector("details").open = false;
            assert(get("identity-dialog").scrollWidth <= get("identity-dialog").clientWidth + 1, "Identity drawer fits its viewport");
            return get("identity-dialog-title").textContent;
        },
        async closed() {
            await wait(() => !get("identity-dialog").open, "Close Identity drawer");
            return true;
        },
        async mechanics() {
            click("tab-mechanics");
            assert(document.querySelectorAll("#sin-coverage .sin-row").length === 7, "Seven sin bars");
            const icons = [...get("sin-coverage").querySelectorAll(".sin-icon")];
            assert(icons.length === 7 && new Set(icons.map(icon => getComputedStyle(icon).clipPath)).size === 7, "Seven distinct Sin icons");
            assert(document.querySelector("#status-links .link-card details"), "Status evidence disclosure");
            assert(get("status-links").textContent.includes("Candidate"), "Text distinguishes evidence state");
            const proof = get("status-links").querySelector(".link-card details");
            proof.open = true;
            assert(proof.querySelector("a[href^='https://']"), "Linked source for status effect");
            proof.open = false;
            for (const role of ["active", "support"]) {
                const roster = new Set([...get(`${role}-roster`).querySelectorAll(".member")].map(card => card.dataset.identity));
                const passives = [...get("view-mechanics").querySelectorAll(`.passive-card[data-role="${role}"]`)];
                assert(new Set(passives.map(card => card.dataset.identity)).size === roster.size, `Passive owners cover ${role} roster`);
                assert(passives.every(card => roster.has(card.dataset.identity) && card.querySelector(".sinner").textContent),
                    `Passive cards bind to exact ${role} Identities`);
            }
            return true;
        },
        async ego() {
            click("tab-ego");
            const cards = [...get("ego-cards").querySelectorAll(".ego-card")];
            assert(cards.length > 3, "Poise example uses multiple equipment categories");
            const occupied = cards.map(card => card.querySelector(".portrait b").textContent + ":" + card.dataset.egoSlot);
            assert(occupied.length === new Set(occupied).size, "One selection per owner and category");
            assert(get("ego-support-context").querySelectorAll("article").length === 5, "Five support summaries");
            assert(get("ego-cards").querySelector(".cost-grid .sin-chip"), "Resource cost chips");
            const card = get("ego-cards").querySelector("article");
            assert(card.querySelector(".ego-mark") && card.querySelector(".portrait b"), "E.G.O. emblem and owner fallback");
            const evidence = card.querySelector("details");
            assert(!evidence.open && !evidence.querySelector("h4").checkVisibility(), "Raw E.G.O. text collapsed");
            evidence.open = true;
            assert(evidence.querySelector("a[href^='https://']").getClientRects().length > 0, "E.G.O. source available");
            for (const heading of ["Механічна роль", "Ресурсна доступність", "Умови використання"]) {
                assert(evidence.textContent.includes(heading), "Separate E.G.O. evidence for " + heading);
            }
            evidence.open = false;
            return true;
        },
        async demo(profile) {
            const button = document.querySelector(`[data-demo="${profile}"]`);
            get("stock-lust").value = profile === "bleed" ? "1" : "";
            button.click();
            await wait(() => !button.disabled && button.hasAttribute("data-current"), `Demo ${profile}`);
            assert(document.querySelectorAll("#active-roster article.member").length === 7, "Demo has seven active cards");
            assert(document.querySelectorAll("#support-roster article.member").length === 5, "Demo has five support cards");
            assert(get("active-roster").querySelector(`.chip[data-status="${profile}"]`), "Demo roster has profile tag");
            click("tab-mechanics");
            assert(get("profile-evidence").querySelector(`.chip[data-status="${profile}"]`), "Evidence matches selected demo");
            click("tab-ego");
            assert(get("ego-cards").querySelector(".ego-card .cost-grid .sin-icon"), "Demo has E.G.O. candidates with costs");
            if (profile === "bleed") {
                const sanguine = get("ego-cards").querySelector('.ego-card[data-ego-slug="sanguine-desire-rodion"]');
                assert(sanguine?.dataset.egoSlot === "WAW" && sanguine.textContent.includes("Зберігає Bleed Count"), "Bleed Count role in Rodion WAW");
                const explanation = sanguine.querySelector(".ego-card-body > details");
                explanation.open = true;
                assert(explanation.textContent.includes("Obsession") && explanation.textContent.includes("Awakening · 15 SP"), "Passive and SP proof");
                assert(explanation.textContent.includes("Наданий запас менший") && explanation.textContent.includes("Потенційні джерела Sin"),
                    "Known stock deficit stays separate from observed sources");
                const lock = [...explanation.querySelectorAll("details")].find(item => item.querySelector("summary").textContent.includes("Зберігає Bleed Count"));
                assert(lock?.textContent.includes("основна ціль") && lock.textContent.includes("до кінця поточного ходу"), "Preservation target and duration");
                const alternate = get("ego-cards").querySelector('details[data-ego-slug="4th-match-flame-rodion"][data-ego-slot="HE"]');
                assert(alternate?.querySelector("summary").textContent.includes("Burn Potency"), "Burn alternative in Rodion HE");
                alternate.closest(".ego-card-body > details").open = true;
                alternate.open = true;
                await wait(() => alternate.textContent.includes("Механічна роль"), "Burn alternative details");
            }
            if (profile === "burn") {
                const flame = get("ego-cards").querySelector('.ego-card[data-ego-slug="4th-match-flame-rodion"]');
                assert(flame?.dataset.egoSlot === "HE" && flame.textContent.includes("Burn Potency"), "Burn application selected in Rodion HE");
            }
            click("tab-roster");
            return {profile, active: 7, support: 5};
        },
        async compare() {
            click("tab-compare");
            get("outgoing-identity").value = "blade_lineage_mentor_meursault";
            get("outgoing-identity").dispatchEvent(new Event("change"));
            get("incoming-identity").value = "dieci_assoc_south_section_4_director_meursault";
            get("identity-comparison").querySelector(".controls button").click();
            await wait(() => get("comparison-result").querySelector(".after-card"), "Identity replacement");
            assert(get("comparison-result").textContent.includes("Dieci"), "Replacement Identity reflected");
            assert(get("comparison-result").textContent.includes("Умови Combat Passive"), "Passive comparison");
            for (const index of [0, 1]) get(`reserve-choice-${index}`).selectedIndex = 1;
            get("reserve-panel").querySelector(".controls button").click();
            await wait(() => get("reserve-result").querySelector(".after-card"), "Analytical reserve scenario");
            return true;
        },
        async supportComparison() {
            click("tab-roster");
            get("support-roster").querySelector(".description-button").click();
            await wait(() => get("identity-dialog").open && get("identity-passives")?.querySelector("details select"), "Alternatives in support drawer");
            const passives = get("identity-passives");
            assert(passives.textContent.includes("Support Passive") && !passives.textContent.includes("Combat Passive"),
                "Support drawer shows Support Passive only");
            const comparison = get("identity-passives").querySelector("details select").closest("details");
            comparison.open = true;
            comparison.querySelector("button").click();
            await wait(() => comparison.querySelector(".after-card"), "Support comparison");
            click("identity-dialog-close");
            return true;
        },
        async controls() {
            get("control-builds").open = true;
            await wait(() => get("controls-result").querySelectorAll("details").length === 18, "Controls load");
            const sample = get("controls-result").querySelector("details");
            sample.open = true;
            sample.querySelector("button").click();
            await wait(() => !get("buildBtn").disabled && document.querySelectorAll("#active-roster .member .tag.verified").length === 7, "Control roster and fixed choices");
            assert(document.querySelectorAll("#support-roster article.member").length === 5, "Control scenario has five supports");
            return true;
        },
        async generated(profile, policy = "mechanical", fixedId = null) {
            for (const remove of get("selected").querySelectorAll("button")) remove.click();
            if (fixedId) {
                get("sinner").value = "Faust";
                get("sinner").dispatchEvent(new Event("change"));
                get("identity").value = fixedId;
                click("addBtn");
                assert(get("count").textContent === "1", "Fixed Identity selected");
            }
            get("profile").value = profile;
            get("selection-policy").value = policy;
            let request, team;
            const fetchOriginal = window.fetch;
            window.fetch = async (url, options) => {
                const response = await fetchOriginal(url, options);
                if (url === "/builder/build") {
                    request = JSON.parse(options.body);
                    team = await response.clone().json();
                }
                return response;
            };
            const start = performance.now();
            try {
                click("buildBtn");
                await wait(() => team && !get("buildBtn").disabled, `Generated ${profile} / ${policy}`);
            } finally {
                window.fetch = fetchOriginal;
            }
            const browserSeconds = (performance.now() - start) / 1000;
            assert(!get("status").classList.contains("error"), get("status").textContent);
            assert(!request.example && request.selection_policy === policy && request.profile_id === profile, "Builder request options");
            assert(team.structure.active_count === 7 && team.structure.support_count === 5, "Valid 7+5 API structure");
            assert(team.structure.distinct_sinners === 12 && team.structure.ego_equipment_status === "valid", "Distinct Sinners and valid equipment");
            assert(new Set([...team.roster.active, ...team.roster.support].map(row => row.sinner)).size === 12, "Unique Sinners");
            const active = team.roster.active.map(row => row.id_code);
            const support = team.roster.support.map(row => row.id_code);
            for (const [role, ids] of Object.entries({active, support})) {
                const shown = [...get(`${role}-roster`).querySelectorAll(".member")].map(card => card.dataset.identity);
                assert(shown.join("|") === ids.join("|"), `UI matched API ${role} roster and order`);
            }
            if (fixedId) {
                assert(request.fixed_identity_ids.includes(fixedId) &&
                    get("active-roster").querySelector(`[data-identity="${fixedId}"] .verified`)?.textContent === "Зафіксовано",
                "UI sends and displays fixed Identity");
            }
            const search = team.mechanical_search;
            const model = team.team_mechanics;
            assert(model?.schema_version === "team_mechanics_v1" &&
                model.component_run.endsWith("/run_catalog_8398cd776ce195a1") &&
                model.component_manifest_sha256 === search.manifest_sha256, "Current component contract");
            assert(search.evaluated_candidates > 0 && search.policy === policy, "Mechanical candidate pool and requested policy");
            assert(search.selected_index === (policy === "baseline" ? 0 : search.mechanical_index), "Selected policy index");
            const selection = get("selection-evidence");
            selection.open = true;
            assert(selection.textContent.includes(model.schema_version) && selection.textContent.includes("Спрацювання в бою невідоме"),
                "Decision and activation uncertainty shown");
            assert(selection.textContent.includes("Базовий Score"), "Baseline comparison shown");
            if (search.mechanical_index > 0) {
                assert(selection.textContent.includes("Потенційний зв’язок") && selection.querySelector("a"), "Linked gain evidence");
            }
            click("tab-ego");
            const equipped = team.ego.equipment.assignments;
            const shownEgo = [...get("ego-cards").querySelectorAll(".ego-card")].map(card =>
                `${card.querySelector(".portrait b").textContent}|${card.dataset.egoSlot}|${card.dataset.egoSlug}`);
            const ego = equipped.map(row => `${row.assigned_sinner}|${row.slot}|${row.ego_id}`);
            assert(ego.length > 0 && shownEgo.join(";") === ego.join(";") && equipped.every(row => row.status === "valid"),
                "UI matched valid API E.G.O. owners, slots and slugs");
            assert(new Set(equipped.map(row => `${row.assigned_sinner}|${row.slot}`)).size === ego.length, "Unique owner/slot");
            click("tab-mechanics");
            assert(get("profile-evidence").querySelector(`.chip[data-status="${profile}"]`), "Mechanics tab matches generated archetype");
            click("tab-roster");
            return {
                profile, policy, request, active, support, ego, fixed: team.fixed_identity_ids,
                decision: search.reason, selected: search.selected_index, proposed: search.mechanical_index,
                candidates: search.evaluated_candidates, manifest: search.manifest_sha256,
                context: search.context_sha256, browser_seconds: browserSeconds, api_seconds: search.request_seconds,
            };
        },
        async mobilePanels() {
            for (const view of ["mechanics", "ego", "compare", "roster"]) {
                click(`tab-${view}`);
                assert(!get(`view-${view}`).hidden && document.documentElement.scrollWidth <= innerWidth, `${view} fits the phone viewport`);
            }
            return true;
        },
    };
})()
