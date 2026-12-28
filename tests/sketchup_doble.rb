# encoding: UTF-8
# Un SketchUp de mentira para probar el complemento de LIV sin tener SketchUp: solo los metodos que usa, con
# los nombres y las rarezas de la API oficial (dentro cuenta en pulgadas; en el suelo la cara sale boca abajo).
#   ruby sketchup_doble.rb <carpeta de complementos> <segundos> [escena]
require 'forwardable'
$stdout.sync = true
class Numeric
  def mm; self / 25.4; end
  def to_mm; self * 25.4; end
end

module Geom
  class Vector3d
    attr_reader :x, :y, :z
    def initialize(x, y, z); @x, @y, @z = x.to_f, y.to_f, z.to_f; end
    def dot(o); x * o.x + y * o.y + z * o.z; end
    def length; Math.sqrt(dot(self)); end
    def angle_between(o); Math.acos([[dot(o) / (length * o.length), 1.0].min, -1.0].max); end
  end
  class Point3d < Vector3d; end
  class BoundingBox
    def initialize; @p = []; end
    def add(*p); p.flatten.each { |q| @p.concat(q.is_a?(BoundingBox) ? q.corners : [q]) }; self; end
    def empty?; @p.empty?; end
    def min; Point3d.new(*[:x, :y, :z].map { |e| @p.map(&e).min }); end
    def max; Point3d.new(*[:x, :y, :z].map { |e| @p.map(&e).max }); end
    def center; empty? ? Point3d.new(0, 0, 0) : Point3d.new(*[:x, :y, :z].map { |e| (min.send(e) + max.send(e)) / 2 }); end
    def diagonal; empty? ? 0.0 : Vector3d.new(max.x - min.x, max.y - min.y, max.z - min.z).length; end
    def corners; empty? ? [] : [min.x, max.x].product([min.y, max.y], [min.z, max.z]).map { |c| Point3d.new(*c) }; end
  end
  class Transformation
    attr_reader :to_a
    def initialize(que = nil)
      @to_a = [1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0, 0, 0, 0, 0, 1.0]
      @to_a = que.map(&:to_f) if que.is_a?(Array)
      @to_a[12], @to_a[13], @to_a[14] = que.x, que.y, que.z if que.is_a?(Vector3d)
    end
    def self.scaling(_p, k); new([k, 0, 0, 0, 0, k, 0, 0, 0, 0, k, 0, 0, 0, 0, 1]); end
    def self.rotation(p, v, a)
      raise 'el doble solo gira sobre la vertical' unless v.x == 0 && v.y == 0
      c, s = Math.cos(a), Math.sin(a) * (v.z < 0 ? -1 : 1)
      new([c, s, 0, 0, -s, c, 0, 0, 0, 0, 1, 0, p.x - c * p.x + s * p.y, p.y - s * p.x - c * p.y, 0, 1])
    end
    def self.axes(o, x, y, z)
      new([x.x, x.y, x.z, 0, y.x, y.y, y.z, 0, z.x, z.y, z.z, 0, o.x, o.y, o.z, 1])
    end
    def *(o)
      a = to_a
      if o.is_a?(Transformation)
        b = o.to_a
        return Transformation.new((0..3).flat_map { |j| (0..3).map { |i| (0..3).map { |k| a[k * 4 + i] * b[j * 4 + k] }.inject(:+) } })
      end
      Point3d.new(*(0..2).map { |i| a[i] * o.x + a[4 + i] * o.y + a[8 + i] * o.z + a[12 + i] })
    end
  end
end

module Geom
  class PolygonMesh
    attr_reader :puntos, :caras
    def initialize(_puntos = 0, _caras = 0); @puntos, @caras = [], []; end
    def add_point(p); @puntos << p; @puntos.length; end                       # se cuentan desde uno
    def add_polygon(*i); @caras << i; @caras.length; end
  end
end

module Sketchup
  Color = Struct.new(:red, :green, :blue)
  Material = Struct.new(:name, :color, :alpha)
  Layer = Struct.new(:name)

  class Entity
    attr_accessor :parent
    def persistent_id; @pid ||= (@@n = (defined?(@@n) ? @@n : 100) + 1); end
  end
  class Drawingelement < Entity
    attr_accessor :material, :hidden
    attr_writer :layer
    def layer; @layer ||= Layer.new('Layer0'); end
    def hidden?; !!hidden; end
  end
  class Edge < Drawingelement
    attr_accessor :soft, :smooth
    attr_reader :faces
    def initialize(*puntas); @faces, @puntas = [], puntas; end
    def bounds; Geom::BoundingBox.new.add(*@puntas); end
  end
  class Face < Drawingelement
    def bounds; Geom::BoundingBox.new.add(*puntos); end
    attr_accessor :puntos
    def initialize(puntos)
      @puntos = puntos
      reverse! if puntos.all? { |p| p.z.abs < 1e-9 } && normal.z > 0          # la rareza del suelo
    end
    def normal; GELA::LivSketchup.mirada(puntos); end
    def reverse!; @puntos = puntos.reverse; self; end
  end

  class Entities
    include Enumerable
    def initialize(dueno); @dueno, @cosas, @lados = dueno, [], {}; end
    attr_accessor :cosas
    def each(&b); @cosas.each(&b); end
    def length; @cosas.length; end
    def mete(e); e.parent = @dueno; @cosas << e; e; end
    def add_face(puntos)
      corto = puntos.each_with_index.any? { |p, i| q = puntos[(i + 1) % puntos.length]; Geom::Vector3d.new(p.x - q.x, p.y - q.y, p.z - q.z).length < 0.001 }
      raise ArgumentError, 'Duplicate points in array' if corto
      cara = mete(Face.new(puntos))
      llave = lambda { |p| [p.x, p.y, p.z].map { |v| (v * 1000).round } }
      puntos.each_with_index do |p, i|
        q = puntos[(i + 1) % puntos.length]
        k = [llave.call(p), llave.call(q)].sort
        (@lados[k] ||= mete(Edge.new(p, q))).faces << cara
      end
      cara
    end
    def clear!; @cosas, @lados = [], {}; true; end
    # Lo ya hecho se puede encoger por debajo de lo que se deja crear: los lados siguen siendo los que eran.
    def transform_entities(t, quienes); quienes.each { |e| e.puntos = e.puntos.map { |p| t * p } if e.is_a?(Face) }; true; end
    def fill_from_mesh(malla, _junta = true, _suave = 0)
      raise ArgumentError, 'Entities must be empty' unless @cosas.empty?
      malla.caras.each do |indices|
        cara = mete(Face.new(indices.map { |i| malla.puntos[i - 1] }))
        indices.each_with_index { |i, k| (@lados[[i, indices[(k + 1) % indices.length]].sort] ||= mete(Edge.new(malla.puntos[i - 1], malla.puntos[indices[(k + 1) % indices.length] - 1]))).faces << cara }
      end
      true
    end
    # Una letra es una caja: aqui importa donde cae el texto, no como es.
    def add_3d_text(texto, _alinea, _letra, _negrita, _cursiva, alto, _tolerancia, z, _relleno, relieve)
      a, b, c = alto * 0.7 * texto.length, alto, z + relieve
      p = [[0, 0, z], [a, 0, z], [a, b, z], [0, b, z], [0, 0, c], [a, 0, c], [a, b, c], [0, b, c]].map { |q| Geom::Point3d.new(*q) }
      [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]].each { |i| add_face(i.map { |k| p[k] }) }
      true
    end
    def add_group; mete(Group.new(ComponentDefinition.new('Group#1', true), Geom::Transformation.new)); end
    def add_instance(d, t); mete(ComponentInstance.new(d, t)); end
    def erase_entities(e); @cosas -= [e].flatten; nil; end
  end

  class ComponentDefinition < Drawingelement
    attr_reader :entities, :name
    attr_accessor :description
    def initialize(name, grupo = false); @name, @grupo, @entities = name, grupo, Entities.new(self); end
    def group?; @grupo; end
    def image?; false; end
    def invalidate_bounds; true; end
    def count_used_instances; Sketchup.active_model.cuantas(self); end
    def bounds; Geom::BoundingBox.new.add(*entities.flat_map { |e| e.is_a?(Face) ? e.puntos : e.respond_to?(:definition) ? e.bounds.corners : [] }); end
  end

  class ComponentInstance < Drawingelement
    attr_accessor :name, :locked, :transformation
    attr_reader :definition
    def initialize(d, t); @definition, @transformation, @name = d, t, ''; end
    def locked?; !!locked; end
    def transform!(t); self.transformation = t * transformation; true; end
    def bounds; Geom::BoundingBox.new.add(*definition.bounds.corners.map { |p| transformation * p }); end
    def manifold?
      e = definition.entities
      e.none? { |x| x.respond_to?(:definition) } && !e.grep(Face).empty? && e.grep(Edge).all? { |a| a.faces.length == 2 }
    end
    def volume
      definition.entities.grep(Face).map { |f| a = f.puntos[0]; f.puntos[1..-1].each_cons(2).map { |b, c|
        a.x * (b.y * c.z - b.z * c.y) - a.y * (b.x * c.z - b.z * c.x) + a.z * (b.x * c.y - b.y * c.x) }.inject(:+) }.inject(:+) / 6
    end
  end
  # En SketchUp de verdad un grupo NO es un ComponentInstance.
  class Group < Drawingelement
    extend Forwardable
    def_delegators :@dentro, :definition, :transformation, :name, :name=, :locked?, :locked=, :bounds, :volume, :manifold?
    def initialize(d, t); @dentro = ComponentInstance.new(d, t); end
    def transform!(t); @dentro.transform!(t); self; end
    def entities; definition.entities; end
  end

  class Lista
    include Enumerable
    def initialize(&nueva); @cosas, @nueva = [], nueva; end
    attr_accessor :cosas
    def each(&b); @cosas.each(&b); end
    def [](n); @cosas.find { |c| c.name == n }; end
    def add(n)
      libre, i = n, 0
      libre = "#{n}##{i}" while self[libre] && (i += 1)
      @cosas << @nueva.call(libre)
      @cosas.last
    end
  end
  class Layers < Lista
    def add(n); self[n] || super; end
  end

  class Camera
    attr_accessor :eye, :target, :up, :fov, :height
    def initialize(e, t, u, p = true, f = 30.0); @eye, @target, @up, @p, @fov, @height = e, t, u, p, f, 10.0; end
    def perspective?; @p; end
  end
  class View
    attr_reader :camera, :paso
    def initialize; @camera, @paso = Camera.new(Geom::Point3d.new(1, 2, 3), Geom::Point3d.new(0, 0, 0), Geom::Vector3d.new(0, 0, 1)), []; end
    def camera=(c); @camera = c; end
    def zoom(q); @paso << "zoom #{q.length}"; self; end
    def zoom_extents; @paso << 'todo'; self; end
    def write_image(o)
      File.open(o[:filename], 'wb') { |f| f.write("\x89PNG\r\n\x1A\n".b + "#{camera.eye.x > camera.target.x ? 'lado' : 'cenital'} #{camera.perspective?} #{@paso.join(',')}") }
      true
    end
  end

  class Model < Entity
    attr_reader :entities, :definitions, :layers, :materials, :selection, :active_view
    attr_accessor :active_path, :title, :path, :pasos
    def initialize
      @entities, @selection, @active_view, @pasos = Entities.new(self), [], View.new, []
      @definitions = Lista.new { |n| ComponentDefinition.new(n) }
      @layers, @materials = Layers.new { |n| Layer.new(n) }, Lista.new { |n| Material.new(n) }
      suyo = ENV['LIV_DOBLE_ABRE']                # el archivo con el que lo ha abierto Windows
      @title, @path = suyo ? [File.basename(suyo, '.skp'), suyo] : ['Casa', 'C:/casa.skp']
    end
    def modified?; !@pasos.empty?; end
    def options; { 'UnitsOptions' => { 'LengthUnit' => 2 } }; end
    def bounds; Geom::BoundingBox.new.add(*entities.flat_map { |e| e.is_a?(Face) ? e.puntos : e.respond_to?(:bounds) ? e.bounds.corners : [] }); end
    def puestas(entities); entities.flat_map { |e| e.respond_to?(:definition) ? [e] + puestas(e.definition.entities) : [] }; end
    def cuantas(d); puestas(entities).count { |e| e.definition.equal?(d) }; end
    def find_entity_by_persistent_id(id); (entities.to_a + puestas(entities)).find { |e| e.persistent_id == id }; end
    def start_operation(t, _rapido = false); @antes = [entities.cosas.dup, definitions.cosas.dup, materials.cosas.dup, layers.cosas.dup]; @va = t; true; end
    def commit_operation; @pasos << @va; puts "hecho: #{@va}"; true; end
    def abort_operation; entities.cosas, definitions.cosas, materials.cosas, layers.cosas = @antes; puts "deshecho: #{@va}"; true; end
    def save_copy(ruta); File.open(ruta, 'wb') { |f| f.write('SketchUp') }; true; end
  end

  def self.active_model; @m; end
  def self.pon(m); @m = m; end
  def self.version; '24.0.594'; end
  def self.add_observer(o); @o = o; true; end
  def self.quita; @o.onQuit; end
  def self.register_extension(e, carga); load File.join($complementos, e.path + '.rb') if carga; true; end
end
TextAlignLeft = 0
class SketchupExtension
  attr_accessor :version, :creator, :description, :name, :path
  def initialize(n, p); @name, @path = n, p; end
end
module UI
  def self.start_timer(_s, _repite = false, &b); $reloj = b; 1; end
  def self.stop_timer(_id); $reloj = nil; end
end
$puestos = []
def file_loaded?(f); $puestos.include?(f); end
def file_loaded(f); $puestos << f; end
$LOADED_FEATURES.push('sketchup.rb', 'extensions.rb')
module Kernel
  alias_method :require_de_verdad, :require
  def require(n); ['sketchup.rb', 'extensions.rb'].include?(n) ? true : require_de_verdad(n); end
end

$complementos, segundos, escena = ARGV
m = Sketchup::Model.new
Sketchup.pon(escena == 'sin-modelo' ? nil : m)
load File.join($complementos, 'liv_sketchup.rb')

# Una caja de tantos milimetros, puesta a mano en unas entidades.
def caja_en(entities, a, b, c, abierta = false)
  p = [[0, 0, 0], [a, 0, 0], [a, b, 0], [0, b, 0], [0, 0, c], [a, 0, c], [a, b, c], [0, b, c]].map { |q| GELA::LivSketchup.punto(q) }
  caras = [[3, 2, 1, 0], [4, 5, 6, 7], [0, 1, 5, 4], [1, 2, 6, 5], [2, 3, 7, 6], [3, 0, 4, 7]]
  caras.pop if abierta
  caras.each { |i| entities.add_face(i.map { |k| p[k] }) }
end
if escena == 'desastre'
  mesa = m.definitions.add('Mesa')
  caja_en(mesa.entities, 1000, 600, 700)
  m.entities.add_instance(mesa, Geom::Transformation.new)
  m.entities.add_instance(mesa, Geom::Transformation.new)
  m.entities.add_instance(mesa, Geom::Transformation.new([2, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 500, 0, 0, 1]))
  m.entities.add_instance(mesa, Geom::Transformation.new([-1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 900, 0, 0, 1])).name = 'Mesa en espejo'
  g = m.entities.add_group
  caja_en(g.definition.entities, 300, 300, 300, true)
  chica = m.entities.add_group
  chica.name = 'Rejilla'
  caja_en(chica.definition.entities, 0.4 * 20, 6, 2)
  chica.transform!(Geom::Transformation.rotation(chica.bounds.center, Geom::Vector3d.new(0, 0, 1), 0.3))
  m.entities.add_face([[0, 0, 0], [50, 0, 0], [0, 50, 0]].map { |q| GELA::LivSketchup.punto(q) })
elsif escena == 'editando'
  m.active_path = [1]
elsif escena == 'mesa'
  mesa = m.definitions.add('Mesa')
  caja_en(mesa.entities, 1000, 600, 700)
  puesta = m.entities.add_instance(mesa, Geom::Transformation.new)
  otra = m.entities.add_instance(mesa, Geom::Transformation.new(GELA::LivSketchup.punto([5000, 0, 0])))
  otra.locked = true
  m.selection << puesta
end
puts 'abierto'
fin = Time.now + segundos.to_f
while Time.now < fin && $reloj
  break Sketchup.quita if File.exist?(File.join(GELA::LivSketchup.buzon, 'cierra'))
  $reloj.call unless escena == 'colgado' && Time.now > fin - segundos.to_f + 0.5
  sleep 0.02
end
v = m.active_view.camera
Sketchup.quita unless escena == 'muere' || $reloj.nil?
puts "camara: #{[v.eye.x, v.eye.y, v.eye.z].inspect} #{v.fov}"
