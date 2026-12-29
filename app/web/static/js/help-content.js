/* BotPanel — contenu des aides contextuelles (« ? »).
   Chaque clé = { title, html }. Le HTML supporte les encadrés .hbox et les
   blocs de code .code-block (avec bouton Copier).
   Le contenu Proxmox (URL + clé dynamiques) est construit dans l'éditeur. */
window.BP_HELP = window.BP_HELP || {};

function _cb(label, code) {
  return '<p class="help-label">' + label + '</p><div class="code-block">' +
    '<button type="button" class="copy-btn" data-copy="' +
    code.replace(/&/g, "&amp;").replace(/"/g, "&quot;") + '">Copier</button><pre>' +
    code.replace(/&/g, "&amp;").replace(/</g, "&lt;") + "</pre></div>";
}

/* ---------- Notifications ---------- */
window.BP_HELP["slug"] = {
  title: "L'identifiant",
  html:
    '<p>C\'est lui que tu appelles pour envoyer la notification (Home Assistant, Proxmox, un script…). Il est tiré du titre, et tu peux le changer.</p>' +
    '<div class="hbox hbox-tip">Minuscules, chiffres et <code>_</code> uniquement. Ex : <code>porte_entree</code>, <code>backup_ovh</code>.</div>' +
    '<p>Une fois la notification créée, garde-le : si tu le changes, change aussi l\'appel dans Home Assistant ou Proxmox.</p>',
};

window.BP_HELP["send_mode"] = {
  title: "Où va le message",
  html:
    '<ul>' +
    '<li><b>Un salon</b> : le message arrive directement dedans. Coche <b>Dans un fil</b> pour le ranger dans un fil du salon.</li>' +
    '<li><b>Un forum</b> : le message va dans un post, que tu choisis ou que tu nommes.</li>' +
    '</ul>' +
    '<div class="hbox hbox-info">Les notifications qui ont le même nom de fil ou de post arrivent au même endroit.</div>',
};

window.BP_HELP["list_group"] = {
  title: "Groupe (rangement du site)",
  html:
    '<p>Ce champ sert <b>uniquement à ranger</b> tes notifications dans la liste du site (par catégorie).</p>' +
    '<div class="hbox hbox-warn"><b>Aucun rapport avec Discord</b> : ça ne change pas où le message est envoyé.</div>',
};

window.BP_HELP["importance"] = {
  title: "Importance",
  html:
    '<ul>' +
    '<li><b>Discret</b> : le message arrive sans son ni alerte (la fonction « message silencieux » de Discord).</li>' +
    '<li><b>Normal</b> : Discord fait comme tu as réglé le salon.</li>' +
    '<li><b>Important</b> : tu es mentionné, donc ça sonne même si le salon est en sourdine.</li>' +
    '</ul>',
};

window.BP_HELP["forum_post"] = {
  title: "Post du forum",
  html:
    '<p>Clique dans le champ pour voir les posts du forum, et tape quelques lettres pour chercher.</p>' +
    '<ul>' +
    '<li>Un post <b>rangé</b> est un post que Discord a archivé parce qu\'il était calme : le prochain envoi le rouvre.</li>' +
    '<li>Un nom qui n\'existe pas encore crée un nouveau post au premier envoi.</li>' +
    '<li>Champ vide : le post prend le titre de la notification.</li>' +
    '</ul>',
};

window.BP_HELP["placeholders"] = {
  title: "Valeurs dynamiques (placeholders)",
  html:
    '<p>Insère des valeurs dans le titre, le message, les champs et le footer :</p>' +
    '<ul>' +
    '<li><code>{state:sensor.x}</code> — l\'état d\'une entité Home Assistant</li>' +
    '<li><code>{state:sensor.x|--}</code> — avec une valeur de secours si HA indispo</li>' +
    '<li><code>{attr:sensor.x:friendly_name}</code> — un attribut précis</li>' +
    '<li><code>{unit:sensor.x}</code> — l\'unité (°C, %, …)</li>' +
    '<li><code>{var:nom}</code> — une valeur envoyée au déclenchement (défaut : <code>{var:nom|--}</code>)</li>' +
    '</ul>' +
    '<div class="hbox hbox-info">L\'aperçu à droite résout les valeurs Home Assistant <b>en direct</b> quand HA est joignable. Le bouton <b>« + entité »</b> insère l\'entité choisie.</div>',
};

window.BP_HELP["valeurs_envoi"] = {
  title: "Valeurs du dernier envoi",
  html:
    '<p>L\'aperçu remplit les <code>{var:…}</code> avec les valeurs du dernier vrai envoi. Tu vois tout de suite un texte trop long ou une image qui manque.</p>' +
    '<p><b>Tester</b> envoie ce que montre l\'aperçu. Les boutons de l\'essai, eux, n\'ont pas ces valeurs : un clic n\'agit pas sur le vrai dernier envoi.</p>' +
    '<div class="hbox hbox-info">Les essais, et les envois sans valeurs, ne changent rien ici.</div>',
};

window.BP_HELP["buttons"] = {
  title: "Boutons",
  html:
    '<ul>' +
    '<li><b>Supprimer</b> / <b>Snooze</b> : gérés par le bot (le Snooze reporte l\'affichage N minutes).</li>' +
    '<li><b>Home Assistant</b> : appelle un service HA au clic (ex. éteindre une lumière).</li>' +
    '<li><b>Lien</b> : ouvre une page (ex. la recette reçue). Gris dans Discord, c\'est imposé.</li>' +
    '<li><b>Webhook</b> : BotPanel appelle une adresse de ton site, qui fait l\'action.</li>' +
    '</ul>' +
    '<p><b>Questions posées au clic</b> : un petit formulaire (quelle pièce ? combien de temps ?), puis l\'action part avec ta réponse.</p>' +
    '<p><b>Demander « Tu es sûr ? »</b> : au clic, une question que toi seul vois. Rien ne se passe avant « Oui ». Pratique pour le garage, l\'alarme ou un redémarrage.</p>' +
    '<div class="hbox hbox-info">Les boutons survivent au redémarrage du bot (identifiants persistants).</div>',
};

window.BP_HELP["btn_form"] = {
  title: "Questions posées au clic",
  html:
    '<p>Discord ouvre une petite fenêtre. Quand tu touches « Envoyer », l\'action part avec tes réponses.</p>' +
    '<p>Chaque réponse remplit une variable, par exemple <code>{var:quelle_piece}</code>. Mets-la dans l\'entité, les données ou l\'adresse du bouton : touche la variable pour la copier.</p>' +
    '<p class="help-label">Écrire les choix, un par ligne</p>' +
    '<pre>* Salon = light.salon\nCuisine = light.cuisine | Allumée le soir</pre>' +
    '<ul>' +
    '<li><b>= valeur</b> : ce que reçoit l\'action. Sans elle, le texte du choix.</li>' +
    '<li><b>| précision</b> : une petite ligne sous le choix.</li>' +
    '<li><b>*</b> au début : choisi d\'avance.</li>' +
    '</ul>' +
    '<p>Des cases à cocher envoient une liste : dans l\'entité, l\'action vise toutes les entités cochées.</p>' +
    '<div class="hbox hbox-info">Un webhook reçoit aussi les réponses à part, dans <code>form</code>. 5 questions et 10 choix par question au plus.</div>',
};

window.BP_HELP["btn_menu"] = {
  title: "Menu •••",
  html:
    '<p>Le bouton quitte la rangée et se range derrière « ••• », au bout des boutons. Pratique pour garder l\'action utile devant.</p>' +
    '<ul>' +
    '<li>Les actions au même « Titre au-dessus » sont regroupées.</li>' +
    '<li>La petite ligne dessous accepte une valeur Home Assistant : <code>{state:light.salon}</code>.</li>' +
    '<li>8 actions au plus. Une action rouge s\'affiche en rouge, les autres couleurs ne comptent pas.</li>' +
    '</ul>' +
    '<div class="hbox hbox-info">Discord ne l\'accepte que dans un message enrichi : la mise en page change toute seule.</div>',
};

window.BP_HELP["snooze_choix"] = {
  title: "Snooze au choix",
  html:
    '<p>Le bouton devient « Me le rappeler… » et demande quand : une durée (15 min, 1 h) ou une heure (20:00 = la prochaine fois qu\'il est 20 h).</p>' +
    '<p>Tu peux aussi demander un rappel sans sonner.</p>' +
    '<div class="hbox hbox-ok">Le rappel est gardé même si BotPanel redémarre.</div>',
};

window.BP_HELP["images"] = {
  title: "Images",
  html:
    '<p>La <b>petite image</b> est à droite du texte, la <b>grande</b> dessous (une affiche de film, une caméra…).</p>' +
    '<p>L\'adresse peut venir de l\'envoi : <code>{var:affiche}</code>. Vide ou invalide, l\'image est laissée de côté et le message part quand même.</p>',
};

window.BP_HELP["mise_en_page"] = {
  title: "Mise en page",
  html:
    '<p>Ajoute des champs, textes, images et séparateurs, puis <b>reste appuyé sur un bloc</b> et glisse-le pour le ranger.</p>' +
    '<ul>' +
    '<li>Un champ ou un texte peut avoir une petite image ou un de tes boutons à sa droite.</li>' +
    '<li><b>Replié sous un titre</b> : le bloc est caché, on touche le titre pour le voir. Pour un journal ou une longue liste. Deux blocs de suite au même titre vont ensemble.</li>' +
    '<li>Titre, puis champs et textes dans l\'ordre voulu, puis une image et les boutons : le message part en <b>classique</b>, avec de vrais champs « côte à côte » en colonnes. Un séparateur, un bouton à droite, un pli ou le menu le font partir en <b>enrichi</b> : pas de colonnes, chaque champ montre son nom puis sa valeur (ou à côté). L\'éditeur dit pourquoi.</li>' +
    '<li>4000 caractères et 40 éléments au plus par message.</li>' +
    '</ul>' +
    '<div class="hbox hbox-tip">Tes notifications existantes ne changent pas tant que tu ne les modifies pas.</div>',
};

window.BP_HELP["btn_link"] = {
  title: "Bouton lien",
  html:
    '<p>Discord ouvre l\'adresse directement, sans passer par BotPanel.</p>' +
    '<p>Elle peut venir de l\'envoi : <code>{var:lien}</code>, rempli par <code>/api/notify</code> :</p>' +
    '<pre>{"id": "nouvelle_recette", "vars": {"lien": "https://…"}}</pre>' +
    '<div class="hbox hbox-tip">Valeur par défaut si la variable manque : <code>{var:lien|https://monsite}</code>. Sans adresse valide, le bouton n\'est pas affiché.</div>',
};

window.BP_HELP["btn_webhook"] = {
  title: "Bouton webhook",
  html:
    '<p>Au clic, BotPanel envoie un <b>POST JSON</b> à cette adresse. Ton site fait l\'action et peut répondre <code>{"message": "Ajouté !"}</code>, affiché à la personne qui a cliqué.</p>' +
    '<p>Corps envoyé :</p>' +
    '<pre>{"event": "button_click", "source": "notification",\n "source_name": "nouvelle_recette", "button": "Ajouter",\n "user": {"id": "…", "name": "…"},\n "vars": {…}, "data": {…}}</pre>' +
    '<p><code>vars</code> = les variables de l\'envoi. <code>data</code> = le JSON « Données envoyées » (accepte <code>{var:...}</code>). L\'adresse accepte aussi <code>{var:...}</code>. <code>form</code> = tes réponses, si le bouton pose des questions.</p>' +
    '<div class="hbox hbox-warn">Vérifie la signature côté site : en-tête <code>X-BotPanel-Signature</code> = <code>sha256=</code> HMAC-SHA256 de <code>&lt;X-BotPanel-Timestamp&gt;.&lt;corps&gt;</code> avec le secret (Paramètres → Intégrations).</div>',
};

window.BP_HELP["webhook_secret"] = {
  title: "Secret des boutons webhook",
  html:
    '<p>Chaque appel d\'un bouton webhook est signé avec ce secret (en-têtes <code>X-BotPanel-Timestamp</code> et <code>X-BotPanel-Signature</code>).</p>' +
    '<p>Ton site recalcule <code>HMAC-SHA256(secret, timestamp + "." + corps)</code> et compare : si ça ne correspond pas, il refuse.</p>' +
    '<div class="hbox hbox-warn"><b>Régénérer</b> invalide l\'ancien secret : remets le nouveau dans tes sites.</div>',
};

window.BP_HELP["fields"] = {
  title: "Champs",
  html:
    '<p>Des <b>cases</b> affichées en grille dans l\'embed Discord (nom + valeur). Idéal pour présenter plusieurs infos proprement.</p>' +
    '<p>En mise en page <b>enrichie</b>, pas de colonnes : chaque champ montre son nom puis sa valeur. Les champs se règlent dans <b>Mise en page</b>, bloc <b>+ Champ</b>.</p>' +
    '<p>Le nom et la valeur acceptent les placeholders (<code>{state:...}</code>, <code>{var:...}</code>).</p>',
};

/* ---------- Commandes ---------- */
window.BP_HELP["commands_intro"] = {
  title: "Commandes slash",
  html:
    '<p>Tes propres commandes Discord (<code>/temperature</code>, <code>/allumer_salon</code>…) : chacune répond un message et/ou déclenche une action Home Assistant.</p>' +
    '<div class="hbox hbox-info">Toujours disponibles en plus : <code>/ha</code> (appeler un service HA autorisé), <code>/clear</code> (vider un salon) et <code>/demande</code> (poser une question à ta maison). Ces trois noms sont réservés.</div>' +
    '<div class="hbox hbox-tip"><b>TESTER</b> exécute la commande depuis le panel, <b>CLONER</b> en fait une copie désactivée. Discord accepte 100 commandes max.</div>',
};

window.BP_HELP["command_action"] = {
  title: "Type d'action",
  html:
    '<ul>' +
    '<li><b>service</b> — appelle <code>domaine.action</code> (ex. <code>light.turn_on</code>) avec entité + data.</li>' +
    '<li><b>script</b> — exécute un script HA (<code>script.&lt;nom&gt;</code>).</li>' +
    '<li><b>scène</b> — active une scène HA.</li>' +
    '<li><b>notification</b> — envoie une notification BotPanel par son slug.</li>' +
    '<li><b>répondre seulement</b> — aucune action, le bot répond juste (ex. afficher une température).</li>' +
    '<li><b>webhook</b> — POST signé vers l\'adresse d\'un site (comme les boutons webhook) ; la réponse du site s\'affiche en message éphémère.</li>' +
    '</ul>' +
    '<div class="hbox hbox-warn">Les noms <code>ha</code> et <code>clear</code> sont réservés.</div>',
};

window.BP_HELP["command_response"] = {
  title: "Réponse d'une commande",
  html:
    '<p>Ce que le bot répond quand quelqu\'un tape la commande.</p>' +
    '<ul>' +
    '<li><b>Valeurs en direct</b> — <code>{state:sensor.temp_salon|--}</code> est remplacé par la vraie valeur au moment de la réponse (le bouton <b>+ entité</b> l\'insère pour toi).</li>' +
    '<li><b>Seulement moi / tout le salon</b> — réponse privée (éphémère) ou visible par tous.</li>' +
    '<li><b>Carte</b> — titre, couleur et grande image (ex. caméra) comme une notification.</li>' +
    '<li><b>Boutons</b> — ajoute des boutons d\'action HA sous la réponse (ex. « Éteindre »).</li>' +
    '</ul>' +
    '<div class="hbox hbox-tip">Type <b>Répondre seulement</b> : parfait pour une commande <code>/temperature</code> qui affiche juste des valeurs.</div>',
};

/* ---------- Monitoring ---------- */
window.BP_HELP["monitoring_intro"] = {
  title: "Blocs de monitoring",
  html:
    '<p><b>Un bloc = un message épinglé sur Discord</b> qui se met à jour tout seul avec les <b>vraies valeurs</b> de Home Assistant (températures, conso, état des portes…).</p>' +
    '<ul>' +
    '<li>Choisis les <b>valeurs</b> à afficher, l\'<b>intervalle</b> de rafraîchissement et le salon.</li>' +
    '<li>Ajoute des <b>boutons</b> d\'action HA sous le message (et un bouton « Actualiser »).</li>' +
    '<li><b>ACTUALISER</b> met le message à jour tout de suite.</li>' +
    '</ul>' +
    '<div class="hbox hbox-info">L\'aperçu montre les valeurs actuelles. Si le message est supprimé sur Discord, il est recréé automatiquement.</div>',
};
window.BP_HELP["monitoring_fields"] = {
  title: "Valeurs affichées",
  html:
    '<ul>' +
    '<li><b>Une entité</b> — affiche sa valeur. L\'unité HA (°C, W, %…) est ajoutée toute seule si tu laisses « Unité » vide. <b>Arrondi</b> pour éviter les 21.4567.</li>' +
    '<li><b>Attribut</b> — lit un attribut au lieu de l\'état (ex. <code>humidity</code> d\'une météo).</li>' +
    '<li><b>Texte libre</b> — combine plusieurs valeurs : <code>{state:sensor.temp|--} °C · {state:sensor.hum|--} %</code>, ou du Jinja HA.</li>' +
    '</ul>' +
    '<div class="hbox hbox-info">L\'aperçu montre les <b>vraies valeurs</b> actuelles de Home Assistant.</div>',
};
window.BP_HELP["monitoring_interval"] = {
  title: "Intervalle de rafraîchissement",
  html:
    '<p>Le message épinglé se met à jour tout seul à cet intervalle (température, conso…).</p>' +
    '<div class="hbox hbox-warn">Minimum <b>30 secondes</b>. Si le message est supprimé sur Discord, il est recréé automatiquement.</div>',
};

window.BP_HELP["notif_intro"] = {
  title: "Notification",
  html:
    '<p>Un message Discord que Home Assistant (ou un webhook) déclenche par son <code>slug</code>.</p>' +
    '<div class="hbox hbox-tip">Modes d\'envoi, placeholders, groupes… tout est détaillé sur la <a href="/aide">page Aide</a>.</div>',
};

window.BP_HELP["coller_config"] = {
  title: "Coller une configuration",
  html:
    '<p>Remplit <b>tout</b> le formulaire depuis un JSON au format <code>botpanel-notification/1</code> (le même que l\'outil Claude <code>create_notification</code>). Rien n\'est enregistré tant que tu n\'appuies pas sur <b>Enregistrer</b>.</p>' +
    '<div class="hbox hbox-tip"><b>1.</b> « Copier le modèle pour un autre site » et donne-le au site ou à l\'assistant.<br>' +
    '<b>2.</b> Il te répond avec le JSON : colle-le ici, puis <b>Remplir le formulaire</b>.</div>' +
    '<p class="help-label">Bon à savoir</p>' +
    '<ul><li><code>channel</code> peut être le <b>nom</b> du salon (sans #, emoji ni accents) : BotPanel trouve l\'id. Un nom de forum passe en mode Forum.</li>' +
    '<li>Le JSON peut être dans un bloc de code ou entouré de texte.</li>' +
    '<li>Slug déjà pris : un suffixe <code>_2</code> est proposé. En modification, le slug actuel est gardé.</li>' +
    '<li>« Copier la configuration de cette notification » sert d\'exemple de style à donner au site.</li></ul>',
};

/* ---------- Paramètres ---------- */
window.BP_HELP["ha_integration"] = {
  title: "Intégration Home Assistant",
  html:
    '<p>Le <b>module BotPanel pour Home Assistant</b> ajoute des boutons, des capteurs et une action pour envoyer tes notifications depuis HA.</p>' +
    '<ul><li><b>HA joignable</b> : BotPanel arrive à parler à Home Assistant.</li>' +
    '<li><b>Module connecté</b> : voir « Utilisée il y a … » sur sa clé, dans Appareils connectés.</li></ul>' +
    '<div class="hbox hbox-tip">Installation : dossier <code>custom_components/botpanel/</code> du dépôt (compatible HACS), puis ajoute l\'intégration avec l\'URL de BotPanel + une clé d\'appareil (Appareils connectés).</div>',
};

window.BP_HELP["color_presets"] = {
  title: "Couleurs préconfigurées",
  html:
    '<p>Ces couleurs apparaissent en <b>pastilles</b> dans les éditeurs (notifications, commandes, monitoring) : un clic applique la couleur.</p>' +
    '<div class="hbox hbox-tip">Donne-leur un nom parlant (<i>Alerte porte</i>, <i>Info confort</i>). Tu peux aussi en créer une depuis un éditeur avec la pastille <b>＋</b>.</div>',
};

window.BP_HELP["fav_channels"] = {
  title: "Channels favoris",
  html:
    '<p>Tes channels les plus utilisés, avec un nom parlant. Ils apparaissent <b>en tête (★)</b> dans la liste des channels de chaque éditeur.</p>' +
    '<div class="hbox hbox-tip">Le plus simple : bouton <b>★ Favori</b> sur un channel de la liste « détectés ». Sinon, ajoute un ID à la main (clic droit sur le salon → Copier l\'identifiant).</div>',
};

window.BP_HELP["forums"] = {
  title: "Channels forum",
  html:
    '<p>Channels de type <b>Forum</b> vus par le bot : utilisables comme destination en mode <b>Forum</b> d\'une notification (un post par groupe).</p>' +
    '<div class="hbox hbox-warn">Le bot doit avoir la permission <b>Send Messages in Threads</b> sur ces channels.</div>',
};

window.BP_HELP["threads"] = {
  title: "Fils et posts actifs",
  html:
    '<p>Quand une notification est en mode <b>Thread</b> ou <b>Forum</b>, elle est rangée dans un fil (ou post) portant le nom de son groupe. La liste montre ceux que BotPanel a créés.</p>' +
    '<div class="hbox hbox-tip"><b>Réinitialiser</b> force la création d\'un nouveau fil au prochain envoi — utile si tu l\'as supprimé à la main sur Discord.</div>',
};

/* ---------- Setup (assistant) ---------- */
window.BP_HELP["discord_token"] = {
  title: "Token du bot Discord",
  html:
    '<p>Crée une application sur le <b>Discord Developer Portal</b> → onglet <b>Bot</b> → <b>Reset Token</b> → <b>Copy</b>.</p>' +
    '<div class="hbox hbox-warn">Garde ce token <b>secret</b>. Aucun « intent privilégié » n\'est nécessaire.</div>' +
    '<p>Invite le bot via <b>OAuth2 → URL Generator</b> (scopes <code>bot</code> + <code>applications.commands</code>), permissions : Send Messages, Embed Links, Manage Messages, Read Message History, Create/Send/Manage Threads, Manage Channels (création de salons depuis le panel).</p>',
};

window.BP_HELP["discord_ids"] = {
  title: "IDs serveur & channels",
  html:
    '<p>Active le <b>mode développeur</b> Discord (Paramètres → Avancés), puis <b>clic droit → Copier l\'identifiant</b> :</p>' +
    '<ul><li><b>Serveur</b> : clic droit sur l\'icône du serveur.</li>' +
    '<li><b>Channel par défaut</b> : clic droit sur le salon des notifications.</li>' +
    '<li><b>Channel monitoring</b> : idem sur le salon de suivi.</li></ul>' +
    '<div class="hbox hbox-info">Les IDs sont de longs nombres, ex. <code>123456789012345678</code>.</div>',
};

window.BP_HELP["ha_token"] = {
  title: "Home Assistant (URL + token)",
  html:
    '<p><b>URL</b> : l\'adresse locale de HA, ex. <code>http://192.168.1.x:8123</code>.</p>' +
    '<p><b>Token</b> : dans HA → <b>profil → Sécurité → Jetons d\'accès longue durée → Créer</b>, puis copie-le.</p>' +
    '<div class="hbox hbox-tip">Le token permet à BotPanel de lire les états et d\'appeler des services HA.</div>',
};

/* ---------- API (déclencher depuis un projet) ---------- */
window.BP_HELP["api_usage"] = {
  title: "Déclencher une notif depuis un projet (API)",
  html:
    '<p>Tu crées la notif <b>ici</b> (avec un slug), et n\'importe quel projet la déclenche par une simple requête HTTP.</p>' +
    _cb("Requête", "POST http://IP_BOTPANEL:8080/api/notify\nAuthorization: Bearer bp_…\nContent-Type: application/json\n\n{ \"id\": \"backup_done\" }") +
    '<p>Avec du texte qui change, mets des <code>{var:nom}</code> dans la notif et envoie les valeurs :</p>' +
    _cb("Avec variables", "{ \"id\": \"backup_done\",\n  \"vars\": { \"vmid\": \"100\", \"duree\": \"2m34s\" } }") +
    '<div class="hbox hbox-warn">Chaque appareil a <b>sa propre clé</b> : Paramètres → Intégrations → Appareils connectés → Ajouter un appareil (droit « notifications »).</div>' +
    '<div class="hbox hbox-info">Guide complet (Python, Node, PHP, Bash) : <code>docs/API.md</code>.</div>',
};

