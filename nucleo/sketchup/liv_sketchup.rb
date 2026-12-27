# encoding: UTF-8
# El complemento de LIV para SketchUp de escritorio. LIV lo pone aqui y lo quita al desconectar.
require 'sketchup.rb'
require 'extensions.rb'

module GELA
  module LivSketchup
    unless file_loaded?(__FILE__)
      extension = SketchupExtension.new('LIV', 'liv_sketchup/main')
      extension.version = '1.2.0'
      extension.creator = 'GELA Engineering Lab'
      extension.description = 'Deja que LIV mire el modelo abierto y ponga equipos en él, con permiso.'
      Sketchup.register_extension(extension, true)
      file_loaded(__FILE__)
    end
  end
end
