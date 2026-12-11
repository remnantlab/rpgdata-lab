class_name RpgData
## Reads what `rpgdata gen` wrote. Copy the data folder to res://data.
##
##     var wolf: Dictionary = RpgData.table("monsters")["forest_wolf"]
##     for item in RpgData.roll_drops(wolf): print(item)


static func table(kind: String) -> Dictionary:
	var path := "res://data/%s.json" % kind
	var parsed: Variant = JSON.parse_string(FileAccess.get_file_as_string(path))
	assert(parsed is Dictionary, "cannot read " + path)
	return parsed


## Item ids a beaten monster leaves behind, one entry for each.
static func roll_drops(monster: Dictionary) -> Array[String]:
	var got: Array[String] = []
	for drop: Dictionary in monster["drops"]:
		if randf() < drop["chance"]:
			for i in randi_range(int(drop["min"]), int(drop["max"])):
				got.append(drop["item"])
	return got
