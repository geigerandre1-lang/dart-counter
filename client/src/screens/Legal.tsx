interface Props {
  page: "impressum" | "datenschutz";
  onClose: () => void;
}

export default function Legal({ page, onClose }: Props) {
  return (
    <div className="min-h-[100dvh] overflow-auto bg-ink-950">
      <article className="safe-pad mx-auto max-w-3xl px-4 py-8 text-slate-300">
        <button type="button" className="text-sm text-slate-400" onClick={onClose}>
          ← Zurück
        </button>
        {page === "impressum" ? <Impressum /> : <Datenschutz />}
      </article>
    </div>
  );
}

function Impressum() {
  return (
    <>
      <h1 className="mt-4 font-display text-4xl text-white">Impressum</h1>
      <h2 className="mt-6 text-xs font-bold uppercase tracking-[0.25em] text-amber-glow">Offenlegung</h2>
      <p className="mt-3 text-sm text-slate-400">Offenlegung gemäß § 25 Mediengesetz</p>
      <p className="mt-4 whitespace-pre-line text-lg text-white">
        {`André Geiger
Ried 41
6531 Ried im Oberinntal`}
      </p>
      <p className="mt-4">Private, nicht kommerzielle Website.</p>
      <p className="mt-8 text-sm text-slate-500">Erstellt mit dem Impressum-Generator von postservice.at</p>
    </>
  );
}

function Datenschutz() {
  return (
    <>
      <h1 className="mt-4 font-display text-4xl text-white">Datenschutz</h1>
      <h2 className="mt-6 text-xs font-bold uppercase tracking-[0.25em] text-amber-glow">
        Erklärung zur Informationspflicht
      </h2>
      <h3 className="mt-6 font-display text-2xl text-white">Datenschutzerklärung</h3>
      <p className="mt-3">
        In folgender Datenschutzerklärung informieren wir Sie über die wichtigsten Aspekte der Datenverarbeitung im
        Rahmen unserer Webseite. Wir erheben und verarbeiten personenbezogene Daten nur auf Grundlage der gesetzlichen
        Bestimmungen (Datenschutzgrundverordnung, Telekommunikationsgesetz 2003).
      </p>
      <p className="mt-4">
        Sobald Sie als Benutzer auf unsere Webseite zugreifen oder diese besuchen wird Ihre IP-Adresse, Beginn sowie
        Beginn und Ende der Sitzung erfasst. Dies ist technisch bedingt und stellt somit ein berechtigtes Interesse iSv
        Art 6 Abs 1 lit f DSGVO.
      </p>

      <h3 className="mt-8 font-display text-2xl text-white">Kontakt mit uns</h3>
      <p className="mt-3">
        Wenn Sie uns, entweder über unser Kontaktformular auf unserer Webseite, oder per Email kontaktieren, dann werden
        die von Ihnen an uns übermittelten Daten zwecks Bearbeitung Ihrer Anfrage oder für den Fall von weiteren
        Anschlussfragen für sechs Monate bei uns gespeichert. Es erfolgt, ohne Ihre Einwilligung, keine Weitergabe Ihrer
        übermittelten Daten.
      </p>

      <h3 className="mt-8 font-display text-2xl text-white">Cookies</h3>
      <p className="mt-3">
        Unsere Website verwendet so genannte Cookies. Dabei handelt es sich um kleine Textdateien, die mit Hilfe des
        Browsers auf Ihrem Endgerät abgelegt werden. Sie richten keinen Schaden an. Wir nutzen Cookies dazu, unser
        Angebot nutzerfreundlich zu gestalten. Einige Cookies bleiben auf Ihrem Endgerät gespeichert, bis Sie diese
        löschen. Sie ermöglichen es uns, Ihren Browser beim nächsten Besuch wiederzuerkennen. Wenn Sie dies nicht
        wünschen, so können Sie Ihren Browser so einrichten, dass er Sie über das Setzen von Cookies informiert und Sie
        dies nur im Einzelfall erlauben. Bei der Deaktivierung von Cookies kann die Funktionalität unserer Website
        eingeschränkt sein.
      </p>

      <h3 className="mt-8 font-display text-2xl text-white">Server-Log Files</h3>
      <p className="mt-3">
        Diese Webseite und der damit verbundene Provider erhebt im Zuge der Webseitennutzung automatisch Informationen
        im Rahmen sogenannter „Server-Log Files“. Dies betrifft insbesondere:
      </p>
      <ul className="mt-3 list-disc space-y-1 pl-5">
        <li>IP-Adresse oder Hostname</li>
        <li>den verwendeten Browser</li>
        <li>Aufenthaltsdauer auf der Webseite sowie Datum und Uhrzeit</li>
        <li>aufgerufene Seiten der Webseite</li>
        <li>Spracheinstellungen und Betriebssystem</li>
        <li>„Leaving-Page“ (auf welcher URL hat der Benutzer die Webseite verlassen)</li>
        <li>ISP (Internet Service Provider)</li>
      </ul>
      <p className="mt-4">
        Diese erhobenen Informationen werden nicht personenbezogen verarbeitet oder mit personenbezogenen Daten in
        Verbindung gebracht.
      </p>
      <p className="mt-4">
        Der Webseitenbetreiber behält es sich vor, im Falle von Bekanntwerden rechtswidriger Tätigkeiten, diese Daten
        auszuwerten oder zu überprüfen.
      </p>

      <h3 className="mt-8 font-display text-2xl text-white">Ihre Rechte als Betroffener</h3>
      <p className="mt-3">
        Sie als Betroffener haben bezüglich Ihrer Daten, welche bei uns gespeichert sind grundsätzlich ein Recht auf:
      </p>
      <ul className="mt-3 list-disc space-y-1 pl-5">
        <li>Auskunft</li>
        <li>Löschung der Daten</li>
        <li>Berichtigung der Daten</li>
        <li>Übertragbarkeit der Daten</li>
        <li>Wiederruf und Widerspruch zur Datenverarbeitung</li>
        <li>Einschränkung</li>
      </ul>
      <p className="mt-4">
        Wenn sie vermuten, dass im Zuge der Verarbeitung Ihrer Daten Verstöße gegen das Datenschutzrecht passiert sind,
        so haben Sie die Möglichkeit sich bei uns (geiger.andre1@gmail.com) oder der Datenschutzbehörde zu beschweren.
      </p>
      <p className="mt-4 whitespace-pre-line">
        {`Sie erreichen uns unter folgenden Kontaktdaten:
Webseitenbetreiber: André Geiger
Telefonnummer:
Email: geiger.andre1@gmail.com`}
      </p>
      <p className="mt-8 text-sm text-slate-500">
        Rechtstext von Quelle: fairesRecht.at in Kooperation mit Rechtsanwalt Arbeitsrecht
      </p>
    </>
  );
}
