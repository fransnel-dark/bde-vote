// BDE-Vote — petits comportements sans dépendance.
(function () {
  "use strict";

  // Confirmation des actions irréversibles : <form data-confirmer="Message">
  document.querySelectorAll("form[data-confirmer]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!window.confirm(form.dataset.confirmer)) {
        event.preventDefault();
      }
    });
  });

  // Ajout dynamique de lignes dans un formset Django :
  // <div data-formset="prefixe"> … <div data-formset-lignes> … <template data-formset-modele> … <button data-formset-ajouter>
  document.querySelectorAll("[data-formset]").forEach(function (bloc) {
    var prefixe = bloc.dataset.formset;
    var total = bloc.querySelector("#id_" + prefixe + "-TOTAL_FORMS");
    var max = bloc.querySelector("#id_" + prefixe + "-MAX_NUM_FORMS");
    var lignes = bloc.querySelector("[data-formset-lignes]");
    var modele = bloc.querySelector("template[data-formset-modele]");
    var bouton = bloc.querySelector("[data-formset-ajouter]");
    if (!total || !lignes || !modele || !bouton) return;

    function majBouton() {
      bouton.disabled = max && parseInt(total.value, 10) >= parseInt(max.value, 10);
    }

    bouton.addEventListener("click", function () {
      var index = parseInt(total.value, 10);
      var html = modele.innerHTML.replace(/__prefix__/g, String(index));
      lignes.insertAdjacentHTML("beforeend", html);
      total.value = String(index + 1);
      var vide = bloc.querySelector("[data-vide]");
      if (vide) vide.remove();
      var nouvelle = lignes.lastElementChild;
      var champ = nouvelle && nouvelle.querySelector("input, textarea");
      if (champ) champ.focus();
      majBouton();
    });

    // Masquer visuellement une ligne cochée « supprimer »
    lignes.addEventListener("change", function (event) {
      if (event.target.matches("input[type=checkbox][name$='-DELETE']")) {
        var ligne = event.target.closest("[data-formset-ligne]");
        if (ligne) ligne.classList.toggle("opacity-50", event.target.checked);
      }
    });
    majBouton();
  });

  // Bulletin : active le bouton « Continuer » dès qu'un choix est fait.
  var bulletin = document.querySelector("form[data-bulletin]");
  if (bulletin) {
    var continuer = bulletin.querySelector("button[type=submit]");
    var majContinuer = function () {
      continuer.disabled = !bulletin.querySelector("input[name=choix]:checked");
    };
    bulletin.addEventListener("change", majContinuer);
    majContinuer();
  }

  // Slogan « machine à écrire » de l'écran de connexion (comme sur dit.sn) :
  // <span data-machine="Phrase 1|Phrase 2">. Désactivé si l'utilisateur limite les animations.
  var machine = document.querySelector("[data-machine]");
  var animationsReduites = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (machine && !animationsReduites) {
    var phrases = machine.dataset.machine.split("|");
    var i = 0, n = phrases[0].length, sens = -1;
    var taper = function () {
      var phrase = phrases[i];
      var delai = sens < 0 ? 35 : 70;
      n += sens;
      if (n >= phrase.length) { n = phrase.length; sens = -1; delai = 2200; }
      else if (n <= 0) { n = 0; sens = 1; i = (i + 1) % phrases.length; delai = 400; }
      machine.textContent = phrase.slice(0, n);
      setTimeout(taper, delai);
    };
    setTimeout(taper, 2200);
  }
})();
