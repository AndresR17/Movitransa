const clave = 'movitransa.cumplimiento.v1';
const formatoFecha = new Intl.DateTimeFormat('es-CO', {
    timeZone: 'America/Bogota', year: 'numeric', month: '2-digit', day: '2-digit',
});
const campos = [
    ['placa', 'Placa'], ['origen', 'Origen'], ['destino', 'Destino'],
    ['cliente', 'Cliente'], ['oferta', 'Oferta'], ['transportadora', 'Transportadora'],
    ['observaciones', 'Observaciones'], ['ubicacion', 'Ubicación'],
    ['cumplimiento', 'Cumplimiento'], ['observacionTrafico', 'Observación de tráfico'],
];

const historial = document.querySelector('#cuadros');
const sinCuadros = document.querySelector('#sin-cuadros');
const sugerencias = document.querySelector('#sugerencias');
const listas = new Map();
const nuevo = document.querySelector('#nuevo');
const editor = document.querySelector('#editor');
const fecha = document.querySelector('#fecha');
const fechaElaboracion = document.querySelector('#fecha-elaboracion');
const filas = document.querySelector('#filas');
const estado = document.querySelector('#estado');
let activo = null;

function cargar() {
    const cuadros = JSON.parse(localStorage.getItem(clave) ?? '[]');
    if (!Array.isArray(cuadros)) throw new Error('Formato de cuadros inválido');
    return cuadros;
}

function guardar({nuevo = false} = {}) {
    try {
        const cuadros = cargar();
        const indice = cuadros.findIndex(cuadro => cuadro.id === activo.id);
        if (indice >= 0) cuadros[indice] = activo;
        else if (nuevo) cuadros.push(activo);
        else {
            abrir(null);
            actualizarHistorial(cuadros);
            actualizarSugerencias(cuadros);
            estado.textContent = 'Este cuadro ya no está guardado.';
            return false;
        }
        localStorage.setItem(clave, JSON.stringify(cuadros));
        estado.textContent = 'Cambios guardados en este navegador.';
        return true;
    } catch {
        estado.textContent = 'No se pudieron guardar los cambios en este navegador.';
        return false;
    }
}

function marcarCuadroActivo() {
    for (const boton of historial.querySelectorAll('button')) {
        boton.setAttribute('aria-current', String(boton.dataset.id === activo?.id));
    }
}

function actualizarHistorial(cuadros) {
    historial.replaceChildren();
    sinCuadros.hidden = cuadros.length > 0;
    for (const cuadro of cuadros.sort((a, b) => b.creado - a.creado)) {
        const momento = new Date(cuadro.creado);
        const hora = momento.toLocaleTimeString('es-CO', {timeZone: 'America/Bogota'});
        const boton = document.createElement('button');
        boton.type = 'button';
        boton.className = 'cuadro-guardado';
        boton.dataset.id = cuadro.id;
        boton.textContent = cuadro.fecha.split('-').reverse().join('/') + ' · ' + hora;
        boton.addEventListener('click', () => {
            try {
                const seleccionado = cargar().find(item => item.id === cuadro.id);
                if (!seleccionado) {
                    actualizarHistorial(cargar());
                    return;
                }
                abrir(seleccionado);
                marcarCuadroActivo();
                estado.textContent = '';
            } catch {
                estado.textContent = 'No se pudo abrir el cuadro guardado.';
            }
        });
        const item = document.createElement('li');
        item.append(boton);
        historial.append(item);
    }
    marcarCuadroActivo();
}

function actualizarSugerencias(cuadros) {
    for (const [campo, lista] of listas) {
        const unicos = new Map();
        for (const cuadro of cuadros) {
            for (const fila of cuadro.filas) {
                const valor = fila[campo]?.trim();
                if (valor) unicos.set(valor.toLocaleLowerCase('es-CO'), valor);
            }
        }
        lista.replaceChildren(...Array.from(unicos.values())
            .sort((a, b) => a.localeCompare(b, 'es-CO'))
            .map(valor => new Option(valor, valor)));
    }
}

function mostrarFila(datos, indice) {
    const fila = filas.insertRow();
    fila.insertCell().textContent = indice + 1;
    for (const [campo, etiqueta] of campos) {
        const control = document.createElement(campo === 'cumplimiento' ? 'select' : 'input');
        if (campo === 'cumplimiento') {
            for (const opcion of ['', 'Cumple', 'No cumple']) {
                control.add(new Option(opcion || 'Pendiente', opcion));
            }
        } else {
            control.type = 'text';
            control.setAttribute('list', listas.get(campo).id);
            control.autocomplete = 'off';
            control.maxLength = campo === 'placa' ? 15 : 250;
            if (campo === 'placa') control.autocapitalize = 'characters';
        }
        control.dataset.campo = campo;
        control.setAttribute('aria-label', etiqueta + ', fila ' + (indice + 1));
        control.value = datos[campo] ?? '';
        control.addEventListener('input', () => {
            datos[campo] = campo === 'placa' ? control.value.toUpperCase().trim() : control.value;
            guardar();
        });
        control.addEventListener('change', () => {
            if (campo === 'placa') control.value = datos[campo] ?? '';
            try {
                actualizarSugerencias(cargar());
            } catch {
                estado.textContent = 'No se pudieron cargar las sugerencias.';
            }
        });
        fila.insertCell().append(control);
    }
    return fila;
}

function abrir(cuadro) {
    activo = cuadro;
    editor.hidden = !cuadro;
    filas.replaceChildren();
    if (!cuadro) return;
    fecha.value = cuadro.fecha;
    fechaElaboracion.dateTime = fechaEnColombia(new Date(cuadro.creado));
    fechaElaboracion.textContent = fechaElaboracion.dateTime.split('-').reverse().join('/');
    cuadro.filas.forEach(mostrarFila);
}

function fechaEnColombia(instante) {
    const partes = Object.fromEntries(formatoFecha.formatToParts(instante).map(({type, value}) => [type, value]));
    return [partes.year, partes.month, partes.day].join('-');
}

fecha.addEventListener('change', () => {
    if (!fecha.reportValidity()) return;
    activo.fecha = fecha.value;
    if (guardar()) actualizarHistorial(cargar());
});

document.querySelector('#eliminar').addEventListener('click', () => {
    if (!window.confirm('¿Eliminar este cuadro del historial?')) return;
    try {
        const cuadros = cargar().filter(cuadro => cuadro.id !== activo.id);
        localStorage.setItem(clave, JSON.stringify(cuadros));
        abrir(null);
        actualizarHistorial(cuadros);
        actualizarSugerencias(cuadros);
        estado.textContent = 'Cuadro eliminado.';
        nuevo.focus();
    } catch {
        estado.textContent = 'No se pudo eliminar el cuadro.';
    }
});

nuevo.addEventListener('click', () => {
    const ahora = new Date();
    abrir({
        id: crypto.randomUUID(),
        creado: ahora.getTime(),
        fecha: fechaEnColombia(ahora),
        filas: [{}],
    });
    if (guardar({nuevo: true})) {
        actualizarHistorial(cargar());
        filas.querySelector('input').focus();
    } else {
        abrir(null);
        marcarCuadroActivo();
    }
});

document.querySelector('#agregar').addEventListener('click', () => {
    const datos = {};
    activo.filas.push(datos);
    mostrarFila(datos, activo.filas.length - 1).querySelector('input').focus();
    guardar();
});

const exportar = document.querySelector('#exportar');
exportar.addEventListener('click', async () => {
    if (!fecha.reportValidity()) return;
    const cuadro = {...activo, fechaElaboracion: fechaEnColombia(new Date(activo.creado))};
    exportar.disabled = true;
    estado.textContent = 'Preparando el archivo Excel…';
    try {
        const respuesta = await fetch(exportar.dataset.url, {
            method: 'POST',
            headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(cuadro),
        });
        if (!respuesta.ok) {
            const error = await respuesta.json().catch(() => null);
            throw new Error(error?.error || 'No se pudo generar el archivo Excel.');
        }
        const url = URL.createObjectURL(await respuesta.blob());
        const enlace = document.createElement('a');
        enlace.href = url;
        enlace.download = 'Cumplimiento-MOVITRANSA-' + cuadro.fecha + '.xlsx';
        document.body.append(enlace);
        enlace.click();
        enlace.remove();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        estado.textContent = 'Archivo Excel generado.';
    } catch (error) {
        estado.textContent = error.message;
    } finally {
        exportar.disabled = false;
    }
});

try {
    for (const [campo] of campos) {
        if (campo === 'cumplimiento') continue;
        const lista = document.createElement('datalist');
        lista.id = 'datos-' + campo;
        listas.set(campo, lista);
        sugerencias.append(lista);
    }
    const cuadros = cargar();
    actualizarHistorial(cuadros);
    actualizarSugerencias(cuadros);
    nuevo.disabled = false;
} catch {
    estado.textContent = 'No se pudo acceder a los cuadros de este navegador.';
}

