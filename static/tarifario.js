const filtros = document.querySelector(".filtros");
const consulta = filtros.elements.q;
const grupo = filtros.elements.grupo;
const conteo = document.querySelector("#conteo-tarifario");
const resultados = document.querySelector("#resultados-tarifario");
const nuevaRuta = document.querySelector("#nueva-ruta");
let espera;
let pendiente;

function cancelarBusqueda() {
    clearTimeout(espera);
    pendiente?.abort();
}

async function filtrar() {
    cancelarBusqueda();
    const solicitud = new AbortController();
    pendiente = solicitud;
    const url = new URL(filtros.action);
    url.search = new URLSearchParams(new FormData(filtros)).toString();
    resultados.setAttribute("aria-busy", "true");

    try {
        const respuesta = await fetch(url, { signal: solicitud.signal });
        if (solicitud.signal.aborted) return;
        if (respuesta.redirected) {
            location.assign(respuesta.url);
            return;
        }
        if (!respuesta.ok) throw new Error("No se pudo filtrar");

        const pagina = new DOMParser().parseFromString(await respuesta.text(), "text/html");
        if (solicitud.signal.aborted) return;
        const tabla = pagina.querySelector("#resultados-tarifario");
        resultados.replaceChildren(...tabla.childNodes);
        conteo.textContent = pagina.querySelector("#conteo-tarifario").textContent;
        nuevaRuta.setAttribute("href", pagina.querySelector("#nueva-ruta").getAttribute("href"));
        history.replaceState(null, "", url);
    } catch {
        if (!solicitud.signal.aborted) {
            conteo.textContent = "No se pudo actualizar la búsqueda. Pulsa Filtrar para reintentar.";
        }
    } finally {
        if (pendiente === solicitud) {
            resultados.removeAttribute("aria-busy");
            pendiente = undefined;
        }
    }
}

function programarBusqueda() {
    cancelarBusqueda();
    espera = setTimeout(filtrar, 250);
}

consulta.addEventListener("input", (evento) => {
    if (!evento.isComposing) programarBusqueda();
});
consulta.addEventListener("compositionend", programarBusqueda);
grupo.addEventListener("change", filtrar);
filtros.addEventListener("submit", (evento) => {
    evento.preventDefault();
    filtrar();
});
