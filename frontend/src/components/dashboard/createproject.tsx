"use client";

import {ChangeEvent, FormEvent, useEffect, useState} from "react";

import {ChevronsUpDown, Heart, Plus} from "lucide-react";

import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
    DialogTrigger,
} from "@/components/ui/dialog";
import {Label} from "@/components/ui/label";
import {Input} from "@/components/ui/input";
import {Popover, PopoverContent, PopoverTrigger} from "@/components/ui/popover";
import {Button} from "@/components/ui/button";
import {
    Command,
    CommandEmpty,
    CommandGroup,
    CommandInput,
    CommandItem,
    CommandList,
} from "@/components/ui/command";
import {formatNumber} from "@/lib/utils";
import {SidebarMenuButton} from "../ui/sidebar";
import Image from "next/image";
import {
    CIcon,
    CppIcon,
    JavaIcon,
    NodeJSIcon,
    PythonIcon,
    RustIcon,
} from "../icons/languages/icons";

const templates = [
    {
        id: 1,
        title: "C",
        icon: CIcon,
        author: "BridgeIDE",
        verified: true,
        likes: 400,
        uses: 9000,
    },
    {
        id: 2,
        title: "C++",
        icon: CppIcon,
        author: "BridgeIDE",
        verified: true,
        likes: 4,
        uses: 90,
    },
    {
        id: 3,
        title: "Java",
        icon: JavaIcon,
        author: "BridgeIDE",
        verified: false,
        likes: 4000,
        uses: 90000,
    },
    {
        id: 4,
        title: "Node.js",
        icon: NodeJSIcon,
        author: "Robert Cubeshorts",
        verified: true,
        likes: 40000,
        uses: 9000000,
    },
    {
        id: 5,
        title: "Python",
        icon: PythonIcon,
        author: "Biggus Dickus",
        verified: false,
        likes: 4,
        uses: 9,
    },
    {
        id: 6,
        title: "Rust",
        icon: RustIcon,
        author: "Femboy Jones",
        verified: false,
        likes: 4,
        uses: 9,
    },
];

function TemplateOption({
    template,
}: {
    template: {
        id: number;
        title: string;
        icon: ({...props}) => JSX.Element;
        author: string;
        verified: boolean;
        likes: number;
        uses: number;
    };
}) {
    return (
        <div className="flex space-x-4 w-full items-center">
            <template.icon className="size-10 fill-foreground" />
            <div className="flex flex-col w-full">
                <div className="flex items-center gap-1">
                    <div className="text-lg whitespace-nowrap">
                        {template.title}
                    </div>
                </div>
                <div className="flex justify-between">
                    <div className="text-xs whitespace-nowrap flex gap-1">
                        <Image
                            src={`https://api.toucanny.net/avatar?userid=${template.author}?width=16`}
                            alt={template.author}
                            width={16}
                            height={16}
                            className="size-4 rounded-full"
                        />
                        @{template.author}
                    </div>
                    <div className="flex gap-2">
                        <div className="flex items-center gap-0.5">
                            <Heart />
                            {formatNumber(template.likes)}
                        </div>
                        <div className="flex items-center gap-0.5">
                            <Plus />
                            {formatNumber(template.uses)}
                        </div>
                    </div>
                </div>
            </div>
        </div>
    );
}

export default function CreateProjectButton({
    sidebar = false,
    SidebarState = "",
}: {
    sidebar?: boolean;
    SidebarState?: "expanded" | "collapsed" | "";
}) {
    const [openTemplateSelect, setOpenTemplateSelect] =
        useState<boolean>(false);
    const [placeholderName, setPlaceholderName] = useState("");
    const [formData, setFormData] = useState({
        projectName: "",
        templateId: 0,
    });

    useEffect(() => {
        fetch(
            `https://api.toucanny.net/username?userid=${new Date().toString()}`
        )
            .then((res) => res.json())
            .then((data) => {
                setPlaceholderName(data.username);
            });
    }, []);

    function handleChangeProjectName(e: ChangeEvent<HTMLInputElement>) {
        setFormData((prevState) => ({
            ...prevState,
            projectName: e.target.value,
        }));
    }

    function handleSubmit(e: FormEvent) {
        e.preventDefault();
        // !TODO
        console.log(formData);
        let submittedFormData = formData;
        if (submittedFormData.projectName === "") {
            submittedFormData.projectName = placeholderName;
        }
        console.dir(submittedFormData);
    }

    return (
        <Dialog>
            <DialogTrigger asChild>
                {sidebar ? (
                    <SidebarMenuButton
                        size="lg"
                        tooltip="Create Project"
                        className={`${
                            SidebarState === "expanded"
                                ? "flex justify-center gap-0"
                                : "pl-1"
                        } bg-primary hover:bg-primary/90 text-primary-foreground hover:text-primary-foreground`}
                    >
                        <div className="p-1 rounded-lg">
                            <Plus className="size-6" />
                        </div>
                        <span className="truncate font-semibold">
                            Create Project
                        </span>
                    </SidebarMenuButton>
                ) : (
                    <Button>
                        <Plus className="size-6" />
                        Create a new Project
                    </Button>
                )}
            </DialogTrigger>
            <DialogContent className="w-[500px] max-w-2xl">
                <DialogHeader>
                    <DialogTitle>Create Project</DialogTitle>
                    <DialogDescription>
                        Choose a template and get started!
                    </DialogDescription>
                </DialogHeader>
                <form className="flex flex-col gap-4" onSubmit={handleSubmit}>
                    <Label>Template</Label>
                    <Popover
                        modal
                        open={openTemplateSelect}
                        onOpenChange={setOpenTemplateSelect}
                    >
                        <PopoverTrigger asChild>
                            <Button
                                variant="outline"
                                role="combobox"
                                aria-expanded={openTemplateSelect}
                                className="w-full justify-between"
                            >
                                {formData.templateId
                                    ? templates.find(
                                          (framework) =>
                                              framework.id ===
                                              formData.templateId
                                      )?.title
                                    : "Select framework..."}
                                <ChevronsUpDown className="opacity-50" />
                            </Button>
                        </PopoverTrigger>
                        {/* <PopoverPortal> */}
                        <PopoverContent className="w-[450px] p-0">
                            <Command>
                                <CommandInput placeholder="Search templates..." />
                                <CommandList>
                                    <CommandEmpty>
                                        No matching templates.
                                    </CommandEmpty>
                                    <CommandGroup>
                                        {templates.map((template) => (
                                            <CommandItem
                                                key={template.id}
                                                value={template.title}
                                                onSelect={(currentValue) => {
                                                    setFormData(
                                                        (prevState) => ({
                                                            ...prevState,
                                                            templateId:
                                                                templates.find(
                                                                    (
                                                                        framework
                                                                    ) =>
                                                                        framework.title ===
                                                                        currentValue
                                                                )!.id ?? 0,
                                                        })
                                                    );
                                                    setOpenTemplateSelect(
                                                        false
                                                    );
                                                }}
                                                className={` ${
                                                    formData.templateId ===
                                                    template.id
                                                        ? "border border-primary"
                                                        : ""
                                                }`}
                                            >
                                                <TemplateOption
                                                    template={template}
                                                />
                                            </CommandItem>
                                        ))}
                                    </CommandGroup>
                                </CommandList>
                            </Command>
                        </PopoverContent>
                        {/* </PopoverPortal> */}
                    </Popover>
                    <Label htmlFor="project-name">Name</Label>
                    <Input
                        id="project-name"
                        placeholder={placeholderName}
                        value={formData.projectName}
                        onChange={(e) => handleChangeProjectName(e)}
                    ></Input>
                    <DialogFooter>
                        {/* <DialogClose asChild> */}
                        <Button type="submit" className="w-full">
                            <Plus />
                            Create
                        </Button>
                        {/* </DialogClose> */}
                    </DialogFooter>
                </form>
            </DialogContent>
        </Dialog>
    );
}
