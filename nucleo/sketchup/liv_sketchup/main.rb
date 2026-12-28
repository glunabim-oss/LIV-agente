# encoding: UTF-8
# Lo que LIV puede hacer dentro de SketchUp, y nada mas: aqui no se ejecuta codigo que llegue de fuera.
#
# LIV y SketchUp se dejan papeles en una carpeta de la persona (el buzon): sin puertos ni red.
#   vivo-<proceso>.json          este SketchUp esta abierto, y con que modelo
#   pide-<proceso>-<numero>.json lo que pide LIV
#   dice-<numero>.json           lo que se contesta
# Cada cambio es una sola operacion: se deshace de una vez con Ctrl+Z.
#
# Las medidas van y vienen en milimetros. SketchUp por dentro cuenta en pulgadas.
# Vale desde SketchUp 2017 (Ruby 2.2): nada de &., filter_map, sum ni rescue dentro de do.
require 'json'

module GELA
  module LivSketchup
    VERSION = '1.3.0'
    LUPA = 100.0                # cuanto se agranda una pieza que a su tamaño no cierra
    CADA = 0.25                 # segundos entre una mirada al buzon y la siguiente
    LATIDO = 2.0                # segundos entre un «sigo aqui» y el siguiente
    TOPE = 3000                 # objetos que se cuentan de un modelo
    MM3 = 25.4**3
    LLANO = 35 * Math::PI / 180 # por debajo de este angulo, la arista entre dos caras curvas no se dibuja
    AQUI = File.dirname(__FILE__.dup.force_encoding('UTF-8'))

    # Lo que se le puede contar a la persona tal cual.
    class Aviso < StandardError; end

    class Salida
      def onQuit
        LivSketchup.apaga
      end

      def expectsStartupModelNotifications
        false
      end
    end

    # ----- El buzon -----

    def self.buzon
      @buzon ||= JSON.parse(File.read(File.join(AQUI, 'sitio.json'), :encoding => 'UTF-8'))['buzon']
    end

    def self.escribe(nombre, dato)
      ruta = File.join(buzon, nombre)
      File.open(ruta + '.tmp', 'w:UTF-8') { |f| f.write(JSON.generate(dato)) }
      veces = 0
      begin
        File.rename(ruta + '.tmp', ruta)
      rescue SystemCallError      # el antivirus, o quien lo este leyendo: un momento y otra vez
        veces += 1
        raise if veces > 5
        sleep(0.04)
        retry
      end
    end

    def self.vivo
      "vivo-#{Process.pid}.json"
    end

    def self.late
      ahora = Time.now.to_f
      return if @latio && ahora - @latio < LATIDO
      @latio = ahora
      escribe(vivo, breve.merge('hora' => ahora))
    end

    def self.apaga
      UI.stop_timer(@reloj) if @reloj
      @reloj = nil
      File.delete(File.join(buzon, vivo))
    rescue StandardError
      nil
    end

    def self.arranca
      return if @reloj
      Sketchup.add_observer(Salida.new) unless @salida
      @salida = true
      @reloj = UI.start_timer(CADA, true) { mira_buzon }
    end

    def self.mira_buzon
      return if @dentro           # un cuadro abierto puede volver a llamar aqui antes de acabar
      @dentro = true
      begin
        late
        mios = Dir.entries(buzon, :encoding => 'UTF-8').select { |n| n =~ /\Apide-#{Process.pid}-\w+\.json\z/ }
        atiende(mios.sort.first) unless mios.empty?
      rescue StandardError => e
        puts "LIV: #{e.class}: #{e.message}" unless @queja == e.message
        @queja = e.message        # una vez: esto pasa cuatro veces por segundo
      ensure
        @dentro = false
      end
    end

    def self.atiende(nombre)
      mio = File.join(buzon, nombre.sub('pide-', 'hace-'))
      File.rename(File.join(buzon, nombre), mio)        # si LIV lo ha retirado, falla y no se hace nada
      pide = JSON.parse(File.read(mio, :encoding => 'UTF-8'))
      begin
        File.delete(mio)
      rescue SystemCallError
        nil                       # ya no se llama «pide-»: no se vuelve a hacer
      end
      return if Time.now.to_f > pide['caduca'].to_f
      begin
        dice = { 'bien' => true, 'dice' => hace(pide['hace'], pide['datos'] || {}) }
      rescue Aviso => e
        dice = { 'bien' => false, 'dice' => e.message }
      rescue StandardError => e
        dice = { 'bien' => false, 'dice' => "SketchUp ha dado un error: #{e.class}: #{e.message}"[0, 400] }
      end
      escribe("dice-#{pide['id']}.json", dice)
    end

    # ----- Lo que sabe hacer -----

    def self.hace(que, datos)
      case que
      when 'estado' then estado
      when 'mira' then mira(datos)
      when 'todo' then todo
      when 'vista' then vista(datos)
      when 'crea' then cambia("LIV: crear #{datos['nombre']}") { crea(datos) }
      when 'coloca' then cambia("LIV: colocar #{datos['equipo']}") { coloca(datos) }
      when 'mueve' then cambia('LIV: mover') { mueve(datos) }
      when 'borra' then cambia('LIV: borrar') { borra(datos) }
      when 'guarda' then guarda(datos)
      else raise Aviso, "Este complemento no sabe hacer «#{que}». Vuelve a instalarlo desde LIV."
      end
    end

    def self.modelo
      Sketchup.active_model || raise(Aviso, 'No hay ningún modelo abierto en SketchUp.')
    end

    # Un cambio entero, o nada.
    def self.cambia(titulo)
      m = modelo
      if m.active_path
        raise Aviso, 'En SketchUp hay un grupo o un componente abierto para editar: ciérralo (Esc) y vuelve a pedírmelo.'
      end
      m.start_operation(titulo, true)
      begin
        sale = yield
        m.commit_operation
        sale
      rescue StandardError
        m.abort_operation
        raise
      end
    end

    def self.breve
      m = Sketchup.active_model
      { 'proceso' => Process.pid, 'sketchup' => Sketchup.version, 'complemento' => VERSION,
        'modelo' => m && m.title, 'ruta' => m && m.path }
    end

    def self.estado
      m = modelo
      breve.merge('cambiado' => m.modified?,
                 'unidad' => m.options['UnitsOptions']['LengthUnit'], 'editando' => !m.active_path.nil?,
                 'elegidos' => m.selection.grep(Sketchup::Drawingelement).first(50).map { |e| e.persistent_id })
    end

    # ----- Mirar -----

    def self.puesto?(e)
      e.is_a?(Sketchup::Group) || e.is_a?(Sketchup::ComponentInstance)
    end

    def self.caja(b)
      return nil if b.empty?
      [b.min, b.max].map { |p| [p.x.to_f * 25.4, p.y.to_f * 25.4, p.z.to_f * 25.4] }
    end

    def self.cuenta(entities)
      { 'caras' => entities.grep(Sketchup::Face).length, 'aristas' => entities.grep(Sketchup::Edge).length,
        'hijos' => entities.to_a.count { |e| puesto?(e) } }
    end

    def self.ficha(e)
      solido = e.manifold?
      { 'id' => e.persistent_id, 'tipo' => e.is_a?(Sketchup::Group) ? 'grupo' : 'componente', 'nombre' => e.name,
        'definicion' => e.definition.name, 'etiqueta' => e.layer.name, 'caja' => caja(e.bounds),
        'matriz' => e.transformation.to_a, 'solido' => solido, 'volumen' => solido ? e.volume * MM3 : nil,
        'oculto' => e.hidden?, 'bloqueado' => e.locked? }.merge(cuenta(e.definition.entities))
    end

    def self.halla(id)
      e = modelo.find_entity_by_persistent_id(id.to_i)
      raise Aviso, "No hay nada con el número #{id} en este modelo. Mira el modelo otra vez." unless e && puesto?(e)
      e
    end

    def self.mira(datos)
      dentro = datos['dentro'] ? halla(datos['dentro']).definition.entities : modelo.entities
      suyos = dentro.to_a.select { |e| puesto?(e) }
      if datos['elegidos']
        elegidos = modelo.selection.to_a
        suyos = suyos.select { |e| elegidos.include?(e) }
      end
      tope = [[datos['tope'].to_i, 1].max, 300].min
      { 'total' => suyos.length, 'suelto' => cuenta(dentro), 'caja' => caja(modelo.bounds),
        'lista' => suyos.first(tope).map { |e| ficha(e) } }
    end

    # El modelo entero, cada definicion una vez: mil copias de una rejilla son una sola que revisar.
    def self.todo
      van = 0
      fichas = lambda do |entities|
        entities.to_a.select { |e| puesto?(e) }.first(TOPE - van).map { |e| van += 1; ficha(e) }
      end
      sale = { 'suelto' => cuenta(modelo.entities), 'caja' => caja(modelo.bounds),
               'unidad' => modelo.options['UnitsOptions']['LengthUnit'], 'raiz' => fichas.call(modelo.entities) }
      dentro = {}
      modelo.definitions.each do |d|
        next if d.image? || d.count_used_instances == 0 || van >= TOPE
        dentro[d.name] = fichas.call(d.entities)
      end
      sale.merge('dentro' => dentro, 'cortado' => van >= TOPE)
    end

    MIRADAS = { 'planta' => [[0, 0, 1], [0, 1, 0]], 'frente' => [[0, -1, 0], [0, 0, 1]], 'atras' => [[0, 1, 0], [0, 0, 1]],
                'derecha' => [[1, 0, 0], [0, 0, 1]], 'izquierda' => [[-1, 0, 0], [0, 0, 1]],
                'iso' => [[1, -1, 0.8], [0, 0, 1]] }

    def self.vista(datos)
      v = modelo.active_view
      antes = v.camera
      ojo, blanco, arriba, lejos = antes.eye, antes.target, antes.up, antes.perspective?
      medida = lejos ? antes.fov : antes.height
      quienes = (datos['de'] || []).map { |id| halla(id) }
      begin
        if MIRADAS[datos['desde']]
          hacia, cielo = MIRADAS[datos['desde']]
          centro = modelo.bounds.center
          lado = [modelo.bounds.diagonal.to_f, 40.0].max
          desde = Geom::Point3d.new(centro.x + hacia[0] * lado, centro.y + hacia[1] * lado, centro.z + hacia[2] * lado)
          v.camera = Sketchup::Camera.new(desde, centro, Geom::Vector3d.new(*cielo), datos['desde'] == 'iso')
        end
        if !quienes.empty?
          v.zoom(quienes)
        elsif MIRADAS[datos['desde']]
          v.zoom_extents
        end
        ruta = File.join(buzon, "vista-#{datos['numero'].to_i}.png")
        bien = v.write_image(:filename => ruta, :width => 1280, :height => 800, :antialias => true, :transparent => false)
        raise Aviso, 'SketchUp no ha podido sacar la imagen.' unless bien
        { 'archivo' => File.basename(ruta) }
      ensure
        vuelta = Sketchup::Camera.new(ojo, blanco, arriba, lejos)
        lejos ? vuelta.fov = medida : vuelta.height = medida
        v.camera = vuelta
      end
    end

    # ----- Cambiar -----

    def self.punto(p)
      Geom::Point3d.new(p[0].to_f.mm, p[1].to_f.mm, p[2].to_f.mm)
    end

    # Hacia donde mira una cara, por el orden de sus puntos.
    def self.mirada(puntos)
      x = y = z = 0.0
      puntos.each_with_index do |a, i|
        b = puntos[(i + 1) % puntos.length]
        x += (a.y.to_f - b.y.to_f) * (a.z.to_f + b.z.to_f)
        y += (a.z.to_f - b.z.to_f) * (a.x.to_f + b.x.to_f)
        z += (a.x.to_f - b.x.to_f) * (a.y.to_f + b.y.to_f)
      end
      Geom::Vector3d.new(x, y, z)
    end

    def self.cerrado?(entities)
      lados = entities.grep(Sketchup::Edge)
      !lados.empty? && lados.all? { |a| a.faces.length == 2 }
    end

    # Cara a cara. `lupa`: hecha mas grande y encogida despues. `salta`: la cara que no sale se deja, y sigue.
    def self.por_caras(entities, pieza, lupa, salta)
      puntos = pieza['puntos'].map { |p| punto(p.map { |v| v.to_f * lupa }) }
      pieza['caras'].each do |indices|
        suyos = indices.map { |i| puntos[i] }
        begin
          cara = entities.add_face(suyos)
        rescue ArgumentError
          cara = nil
        end
        return false unless cara || salta
        # En el suelo SketchUp pone la cara boca abajo sin mirar el orden de los puntos.
        cara.reverse! if cara && cara.normal.dot(mirada(suyos)) < 0
      end
      if lupa != 1
        entities.transform_entities(Geom::Transformation.scaling(Geom::Point3d.new(0, 0, 0), 1.0 / lupa), entities.to_a)
      end
      cerrado?(entities)
    end

    # De una vez, como malla: SketchUp no junta ni corta nada por su cuenta.
    def self.por_malla(entities, pieza)
      malla = Geom::PolygonMesh.new(pieza['puntos'].length, pieza['caras'].length)
      suyos = pieza['puntos'].map { |p| malla.add_point(punto(p)) }
      pieza['caras'].each { |indices| malla.add_polygon(*indices.map { |i| suyos[i] }) }
      entities.fill_from_mesh(malla, true, 0)
      cerrado?(entities)
    end

    # SketchUp junta los puntos que estan a menos de unas centesimas de milimetro y no hace aristas mas cortas: una
    # pieza con detalles muy finos se le queda abierta. Entonces se prueba de otras maneras, y si ninguna cierra se
    # deja puesta igual: se ve bien, y se dice cual es. Devuelve si ha cerrado.
    def self.solido(entities, pieza)
      maneras = [lambda { por_caras(entities, pieza, 1, false) }, lambda { por_caras(entities, pieza, LUPA, false) },
                 lambda { por_malla(entities, pieza) }, lambda { por_caras(entities, pieza, 1, true) }]
      bien = maneras.any? do |hazla|
        entities.clear! unless entities.length == 0
        begin
          hazla.call
        rescue ArgumentError, RuntimeError, TypeError, NoMethodError
          false
        end
      end
      raise Aviso, "SketchUp no ha podido hacer «#{pieza['nombre']}»." if entities.grep(Sketchup::Face).empty?
      suaviza(entities) if pieza['curva']
      bien
    end

    def self.suaviza(entities)
      entities.grep(Sketchup::Edge).each do |a|
        caras = a.faces
        next unless caras.length == 2 && caras[0].normal.angle_between(caras[1].normal) < LLANO
        a.soft = true
        a.smooth = true
      end
    end

    def self.material(color, opacidad)
      return nil unless color || opacidad
      color ||= '#ffffff'
      nombre = opacidad ? "LIV #{color} #{(opacidad.to_f * 100).round}%" : "LIV #{color}"
      m = modelo.materials[nombre]
      return m if m
      m = modelo.materials.add(nombre)
      m.color = Sketchup::Color.new(*color.delete('#').scan(/../).map { |c| c.to_i(16) })
      m.alpha = opacidad.to_f if opacidad
      m
    end

    # Donde se pone un equipo: su punto de insercion, y girado sobre la vertical que pasa por el.
    def self.sitio(en, giro)
      origen = Geom::Point3d.new(0, 0, 0)
      Geom::Transformation.new(punto(en)) *
        Geom::Transformation.rotation(origen, Geom::Vector3d.new(0, 0, 1), giro.to_f * Math::PI / 180)
    end

    # Hacia donde mira un texto: su derecha, su arriba y hacia donde sale.
    CARAS = { 'frente' => [[1, 0, 0], [0, 0, 1], [0, -1, 0]], 'atras' => [[-1, 0, 0], [0, 0, 1], [0, 1, 0]],
              'derecha' => [[0, 1, 0], [0, 0, 1], [1, 0, 0]], 'izquierda' => [[0, -1, 0], [0, 0, 1], [-1, 0, 0]],
              'arriba' => [[1, 0, 0], [0, 1, 0], [0, 0, 1]], 'abajo' => [[-1, 0, 0], [0, 1, 0], [0, 0, -1]] }

    # Un texto en relieve, centrado en su punto. Las letras las hace SketchUp.
    def self.texto(entities, pieza)
      bien = entities.add_3d_text(pieza['texto'], TextAlignLeft, 'Arial', pieza['negrita'] ? true : false, false,
                                  pieza['alto'].to_f.mm, 0.0, 0.0, true, pieza['relieve'].to_f.mm)
      hay = entities.to_a
      raise Aviso, "SketchUp no ha podido escribir «#{pieza['texto']}»." if !bien || hay.empty?
      caja = Geom::BoundingBox.new
      hay.each { |e| caja.add(e.bounds) }
      medio = Geom::Transformation.new(Geom::Point3d.new(-caja.center.x, -caja.center.y, 0))
      ejes = (CARAS[pieza['cara']] || CARAS['frente']).map { |v| Geom::Vector3d.new(*v) }
      gira = Geom::Transformation.rotation(Geom::Point3d.new(0, 0, 0), Geom::Vector3d.new(0, 0, 1), pieza['gira'].to_f * Math::PI / 180)
      Geom::Transformation.axes(punto(pieza['en']), *ejes) * gira * medio
    end

    def self.crea(datos)
      vieja = datos['sustituye'] ? mios([datos['sustituye']])[0] : nil
      equipo = modelo.definitions.add(datos['nombre'])
      equipo.description = datos['descripcion'].to_s
      textos = []
      abiertas = []
      datos['piezas'].each do |pieza|
        copias = pieza['copias']
        if pieza['forma'] == 'texto'
          una = modelo.definitions.add("#{equipo.name} - #{pieza['nombre']}")
          va = texto(una.entities, pieza)
          textos += (copias || [[0, 0, 0]]).map { |c| [una, Geom::Transformation.new(punto(c)) * va, pieza] }
          next
        elsif copias
          una = modelo.definitions.add("#{equipo.name} - #{pieza['nombre']}")
          bien = solido(una.entities, pieza)
          puestas = copias.map { |c| equipo.entities.add_instance(una, Geom::Transformation.new(punto(c))) }
        else
          grupo = equipo.entities.add_group
          bien = solido(grupo.entities, pieza)
          grupo.name = pieza['nombre']
          puestas = [grupo]
        end
        pinta = material(pieza['color'], pieza['opacidad'])
        puestas.each { |e| e.material = pinta } if pinta
        abiertas << pieza['nombre'] unless bien && puestas[0].manifold?
      end
      equipo.invalidate_bounds
      hay = caja(equipo.bounds)
      quiere = datos['caja']
      justa = hay && [0, 1].all? { |i| [0, 1, 2].all? { |j| (hay[i][j] - quiere[i][j]).abs < 0.5 } }
      raise Aviso, 'El equipo no ha salido con las medidas pedidas, así que no he puesto nada.' unless justa || !abiertas.empty?
      # Los textos, despues de comprobar las medidas: sus letras son de SketchUp y no se saben de antemano.
      textos.each do |una, donde, pieza|
        puesto = equipo.entities.add_instance(una, donde)
        pinta = material(pieza['color'], pieza['opacidad'])
        puesto.material = pinta if pinta
      end
      equipo.invalidate_bounds
      donde = vieja && datos['mismo_sitio'] ? vieja.transformation : sitio(datos['en'], datos['giro'])
      puesto = modelo.entities.add_instance(equipo, donde)
      puesto.layer = modelo.layers.add(datos['etiqueta']) if datos['etiqueta']
      if vieja
        puesto.layer = vieja.layer unless datos['etiqueta']
        modelo.entities.erase_entities([vieja])
      end
      ficha(puesto).merge('abiertas' => abiertas)
    end

    def self.coloca(datos)
      equipo = modelo.definitions[datos['equipo']]
      unless equipo && !equipo.image? && !equipo.group?
        raise Aviso, "En este modelo no hay ningún componente que se llame «#{datos['equipo']}»."
      end
      etiqueta = datos['etiqueta'] && modelo.layers.add(datos['etiqueta'])
      datos['sitios'].map do |s|
        puesto = modelo.entities.add_instance(equipo, sitio(s['en'], s['giro']))
        puesto.layer = etiqueta if etiqueta
        ficha(puesto)
      end
    end

    # Solo lo que esta suelto en el modelo: tocar algo de dentro de un componente cambia todas sus copias.
    def self.mios(ids)
      ids.map do |id|
        e = halla(id)
        nombre = e.name.empty? ? e.definition.name : e.name
        raise Aviso, "«#{nombre}» está bloqueado en SketchUp: desbloquéalo tú si quieres que lo toque." if e.locked?
        raise Aviso, "«#{nombre}» está dentro de otro componente. Solo toco lo que está suelto en el modelo." unless e.parent == modelo
        e
      end
    end

    def self.mueve(datos)
      mios(datos['ids']).map do |e|
        if datos['giro'].to_f != 0
          e.transform!(Geom::Transformation.rotation(e.bounds.center, Geom::Vector3d.new(0, 0, 1), datos['giro'].to_f * Math::PI / 180))
        end
        e.transform!(Geom::Transformation.new(punto(datos['por']))) if datos['por']
        ficha(e)
      end
    end

    def self.borra(datos)
      suyos = mios(datos['ids'])
      fichas = suyos.map { |e| ficha(e) }
      modelo.entities.erase_entities(suyos)
      fichas
    end

    def self.guarda(datos)
      raise Aviso, 'Ya hay un archivo con ese nombre.' if File.exist?(datos['ruta'])
      raise Aviso, 'SketchUp no ha podido guardar la copia.' unless modelo.save_copy(datos['ruta'])
      { 'ruta' => datos['ruta'] }
    end

    arranca
  end
end
