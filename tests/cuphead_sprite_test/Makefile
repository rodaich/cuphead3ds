# Minimal native 3DS sprite smoke test for Cuphead-extracted PNGs.
.SUFFIXES:
ifeq ($(strip $(DEVKITARM)),)
$(error "Please set DEVKITARM to your devkitARM installation")
endif
TOPDIR ?= $(CURDIR)
include $(DEVKITARM)/3ds_rules

TARGET := CupheadSpriteTest
APP_TITLE := Cuphead Sprite Test
APP_DESCRIPTION := Native Citro2D sprite pipeline validation
APP_AUTHOR := Cuphead3DS
BUILD := build
SOURCES := source
DATA :=
INCLUDES :=
GRAPHICS := gfx
ROMFS := romfs
GFXBUILD := $(ROMFS)/gfx
ARCH := -march=armv6k -mtune=mpcore -mfloat-abi=hard -mtp=soft
CFLAGS := -g -Wall -O2 -std=gnu11 -mword-relocations -ffunction-sections $(ARCH) -D__3DS__ $(INCLUDE)
LDFLAGS := -specs=3dsx.specs -g $(ARCH) -Wl,-Map,$(notdir $*.map)
LIBS := -lcitro2d -lcitro3d -lctru -lm
LIBDIRS := $(CTRULIB)

ifneq ($(strip $(ICON)),)
export APP_ICON := $(TOPDIR)/$(ICON)
endif

ifneq ($(BUILD),$(notdir $(CURDIR)))
export OUTPUT := $(CURDIR)/$(TARGET)
export TOPDIR := $(CURDIR)
export VPATH := $(CURDIR)/$(SOURCES) $(CURDIR)/$(GRAPHICS)
export DEPSDIR := $(CURDIR)/$(BUILD)
CFILES := $(notdir $(wildcard $(SOURCES)/*.c))
GFXFILES := $(notdir $(wildcard $(GRAPHICS)/*.t3s))
export OFILES_SOURCES := $(CFILES:.c=.o)
export OFILES_BIN := $(addsuffix .o,$(notdir $(wildcard $(DATA)/*.*))) $(GFXFILES:.t3s=.t3x.o)
export OFILES := $(OFILES_BIN) $(OFILES_SOURCES)
export HFILES := $(GFXFILES:.t3s=.h)
export INCLUDE := -I$(CURDIR)/$(BUILD) -I$(CTRULIB)/include
export LIBPATHS := -L$(CTRULIB)/lib
export _3DSXDEPS := $(OUTPUT).smdh
export _3DSXFLAGS += --smdh=$(CURDIR)/$(TARGET).smdh --romfs=$(CURDIR)/$(ROMFS)
.PHONY: all clean
all: $(BUILD) $(GFXBUILD) $(DEPSDIR) $(patsubst %.t3s,$(GFXBUILD)/%.t3x,$(GFXFILES))
	@$(MAKE) --no-print-directory -C $(BUILD) -f $(CURDIR)/Makefile
$(BUILD) $(GFXBUILD):
	@mkdir -p $@
clean:
	@rm -rf $(BUILD) $(TARGET).3dsx $(TARGET).elf $(TARGET).smdh
$(GFXBUILD)/%.t3x: $(GRAPHICS)/%.t3s
	@tex3ds -i $< -o $@
else
$(OUTPUT).3dsx: $(OUTPUT).elf $(_3DSXDEPS)
$(OFILES_SOURCES): $(HFILES)
$(OUTPUT).elf: $(OFILES)
%.t3x.o %_t3x.h: %.t3x
	$(bin2o)
-include $(DEPSDIR)/*.d
endif
